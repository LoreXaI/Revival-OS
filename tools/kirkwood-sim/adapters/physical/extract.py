"""Deterministic, allow-listed reducer. Only re-import from pinned input bytes."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import re
from statistics import median
import subprocess

from . import HERE, NS, SPLIT_SHA, check, sessions

ETH = '3d40776c54bf49a00fc706f52dc1fc9c4d3e793c'
MD = '16f0401fae4cf247e626e9d286f1d2ab44a0ad4f'
SMB = 'a7ea1b4ac7088a586804c0d31ba2ab07faddc455'
LOGS = {
    '224259': ('tx0', 0), '225118': ('tx64', 64), '230300': ('rx250-tx32', 32),
    '231138': ('rx250-tx128', 128), '231441': ('rx250-tx128-retry', 128),
}
CPU = 'user nice system idle iowait irq softirq steal'.split()
BASE = set('rx_bytes tx_bytes rx_packets tx_packets rx_errors tx_errors rx_dropped '
           'tx_dropped irq good_frames_sent rx_discard rx_overrun'.split())
C0 = {'c0_' + k for k in (
    'irq_total irq_handled irq_none irq_other napi_schedule_calls napi_polls '
    'napi_zero_budget napi_repoll_requests napi_complete_calls poll_without_work '
    'tx_reclaimed rx_processed rx_refilled tx_kick_attempts link_serviced rx_refill_failed'
).split()}


def as_ns(seconds):
    return round(seconds * NS)


def unique(items):
    result = {}
    for key, value in items:
        check(key not in result, 'duplicate input key')
        result[key] = value
    return result


class Inputs:
    def __init__(self, repo, archive):
        self.repo, self.archive = repo, archive
        self.digests = {}

    def read(self, rel, rev=None):
        if rev:
            name = rev + ':docs/evidence/v1.91-rc1/' + rel
            data = subprocess.check_output(['git', '-C', self.repo, 'show', name])
        else:
            name = 'archive/' + rel
            data = (self.archive / rel).read_bytes()
        self.digests[name] = sha256(data).hexdigest()
        return data.decode()

    def obj(self, rel, rev=None):
        return json.loads(self.read(rel, rev), object_pairs_hook=unique)

    def lines(self, rel):
        return [json.loads(line, object_pairs_hook=unique) for line in self.read(rel).splitlines()]


def delta(a, b):
    check(type(a) is int and type(b) is int and 0 <= a <= b, 'invalid or reset counter')
    return b - a


def differences(a, b):
    check(a.keys() == b.keys(), 'changed counter set')
    fields = a.keys() & (BASE | C0)
    if a.keys() & C0:
        check(C0 <= fields and a['c0_irq_snapshots'] == b['c0_irq_snapshots'] == 0,
              'incomplete C0 or MMIO probes')
    return {k: delta(a[k], b[k]) for k in fields}


def record(sid, index, load, duration, coverage, config):
    return dict(session=sid, index=index, load=load, duration_ns=duration, coverage_ns=coverage,
                config=config, status='success', context={},
                outcome={'censored': False},
                window=dict(raw_deltas={}, denominators={}, metrics={}, sample_counts={},
                            flags=['aggregate'], missing_reasons={}))


def distribution(w, values):
    w['sample_counts']['dashboard'] = len(values)
    if values:
        w['percentile_method'] = 'nearest_rank'
        for pct in (95, 99):
            w['metrics'][f'dashboard_p{pct}_ns'] = sorted(values)[math.ceil(len(values)*pct/100)-1]
    else:
        w['missing_reasons']['dashboard'] = 'no successful samples'


def cpu(x, ticks):
    check(len(ticks) == len(CPU) and all(t >= 0 for t in ticks), 'CPU ticks')
    raw = x['window']['raw_deltas']
    for name, ticks_ctx in zip(CPU, ticks):
        raw['cpu_' + name + '_ns'] = ticks_ctx * 10_000_000  # CLK_TCK=100
    busy = sum(raw['cpu_' + k + '_ns'] for k in CPU if k not in ('idle', 'iowait', 'steal'))
    if 'client_ns' in x['window']['denominators']:
        raw['counter_busy_ns'] = busy
        x['window']['missing_reasons']['cpu_ns'] = 'client and counter coverage differ'
    else:
        x['outcome']['cpu_ns'] = busy


def tcp(w, obj, p, offer):
    check(obj['nfs_offer'] == offer and obj['start_s'] == p['start']
          and obj['end_s'] == p['end'], 'TCP endpoints')
    w['missing_reasons']['rtt'] = 'no TCP RTT in capture'
    for svc in ('smb', 'nfs'):
        s = obj['services'][svc]
        prefix = 'tcp_' + svc
        if s['status'] != 'single_pair' or len(s['deltas']) != 1 or s['regressed']:
            w['missing_reasons'][prefix] = 'ambiguous pair or reset'
            continue
        w['denominators'][prefix + '_ns'] = s['elapsed_us'] * 1000
        # A unique socket pair within this service and window. Never copy identifiers.
        pair = next(iter(s['deltas'].values()))
        for key in ('bytes_sent', 'bytes_acked', 'bytes_received', 'bytes_retrans', 'total_retrans'):
            w['raw_deltas'][prefix + '_' + key] = delta(0, pair[key])


def observed(x, p):
    a, b = p['before'], p['after']
    check(all(s['coherent'] and s['sync_action'] == 'idle' and s['clk_tck'] == 100
              and s['degraded'] == s['mismatch_cnt'] == s['ext4_errors'] == 0
              for s in (a, b)), 'incoherent snapshot')
    check(a['uptime'] <= a['uptime_end'] < b['uptime'] <= b['uptime_end'], 'counter order')
    w, outcome = x['window'], x['outcome']
    raw, metrics = w['raw_deltas'], w['metrics']
    lo, hi = a['port_eth0'], b['port_eth0']
    x['context'].update(unhandled_endpoints=[lo['unhandled'], hi['unhandled']],
                        cold_start=p['cold_start'], warm_verified=p['warm_verified'])
    if hi['tx_bytes'] < lo['tx_bytes']:
        x['context']['tx_bytes_endpoints'] = [lo['tx_bytes'], hi['tx_bytes']]
        w['missing_reasons']['tx_bytes'] = 'regression, unproved wrap'
        w['flags'].append('tx_bytes_regression')
        lo, hi = ({k:v for k,v in s.items() if k != 'tx_bytes'} for s in (lo, hi))
    raw.update(differences(lo, hi))
    check(all(raw[k] == 0 for k in ('rx_errors', 'tx_errors', 'rx_dropped',
                                    'tx_dropped', 'rx_overrun')), 'Ethernet error')
    outcome['drops'] = raw['rx_dropped'] + raw['tx_dropped']
    raw['irq_eth30'] = raw.pop('irq')
    for k in ('storage', 'cesa'):
        raw['irq_' + k] = delta(a['irq'][k], b['irq'][k])
    raw['md_read_sectors'] = delta(0, p['md_read_sectors'])
    for j, sectors in enumerate(p['member_read_sectors']):
        raw[f'm{j}_read_sectors'] = delta(0, sectors)
    mid = lambda s: (s['uptime'] + s['uptime_end']) / 2
    counter = as_ns(mid(b) - mid(a))
    check(counter == as_ns(p['stats']['interval_s']), 'counter midpoint')
    w['denominators']['counter_ns'] = counter
    x['context'].update(first_span_ns=as_ns(a['uptime_end']-a['uptime']),
                        last_span_ns=as_ns(b['uptime_end']-b['uptime']))
    cpu(x, [delta(i, j) for i, j in zip(a['cpu'][:8], b['cpu'][:8])])
    check(raw['counter_busy_ns'] == round(p['stats']['busy_ms'] * 10**6), 'CPU total')
    smb, nfs = p['smb'], p['nfs']
    check(smb['digest_match'] and nfs['verified'] and smb['status'] == 'bench_cutoff'
          and p['smb_bytes'] == smb['delivered_bytes'] <= smb['local_bytes']
          and p['nfs_bytes'] == nfs['delivered_bytes'], 'client integrity')
    raw.update(smb_bytes=p['smb_bytes'], nfs_bytes=p['nfs_bytes'],
               smb_verified_including_tail_bytes=smb['local_bytes'])
    outcome.update(integrity=True, progress=True, useful_bytes=raw['smb_bytes']+raw['nfs_bytes'])
    w['flags'].extend(['unmatched_intervals', 'smb_bench_cutoff'])
    if smb['local_bytes'] > raw['smb_bytes']:
        w['flags'].append('excluded_post_deadline_bytes')
    w['missing_reasons'].update(cpu_ms_MiB='different clocks and coverage',
                                refill_attempts='only successes and failures counted',
                                completion_result='no return value', rearm='not sampled',
                                ext='no MMIO snapshot', skb='only netdev packet counts')
    if 'good_frames_sent' not in raw:
        w['missing_reasons']['mac_tx_frames'] = 'no MAC sample'
    if 'c0_napi_polls' not in raw:
        w['missing_reasons']['c0'] = 'OFF'
    metrics.update(throughput_Bps=outcome['useful_bytes']*NS/x['coverage_ns'],
                   smb_Bps=raw['smb_bytes']*NS/x['coverage_ns'],
                   nfs_Bps=raw['nfs_bytes']*NS/x['coverage_ns'],
                   smb_pause_ns=as_ns(max(smb[k] for k in
                       ('first_progress_s', 'max_between_progress_s', 'terminal_s'))),
                   irq_eth_per_s=raw['irq_eth30']*NS/counter,
                   softirq_fraction=raw['cpu_softirq_ns']/counter)
    if 'c0_napi_polls' in raw:
        metrics['poll_per_s'] = raw['c0_napi_polls']*NS/counter


def ethernet(src, sid, family, builds):
    root = sid + '/'
    meta = src.obj(root + 'run.json')
    phases = src.lines(root + 'phases.jsonl')
    guard = src.obj(root + 'irq-guard.json')
    health, = [e['samples'] for e in src.lines(root + 'events.jsonl')
               if e['marker'] == 'watcher-closed']
    failure = health[-1].get('failure')
    aborted = failure == 'heartbeat-expired'
    build, code = sid.rsplit('-', 1)
    check(src.obj(root + 'cleanup.json')['verified'] and guard and
          meta['build'] == build and meta['notes'] == builds[build]['notes_sha256']
          and meta['vector'] == 30 and meta['seconds'] == 60 and
          meta['offer_mib_s'] == [8, 0, 0, 8, 8, 0], 'run or build mismatch')
    check((aborted and len(phases) == 2) or (not failure and len(phases) == 6),
          'unexpected session length')
    peak = max(g.get('irq_per_s', 0) for g in guard)
    check(peak < meta['irq_limit'] and all(g['unhandled_state'] == 'unchanged'
          and not g['last_changed'] for g in guard), 'IRQ monitor')
    config = dict(driver_stage=build.split('-')[0], kernel_sha=builds[build]['zImage_sha256'],
                  md_profile='idle', instrumentation=build + '+' + family, rx_budget=64)
    if build.startswith(('c1', 'c2')):
        config['tx_credit'] = 64
    if build.startswith('c2'):
        config['refill_credit'] = 64
    if family == 'tcp':
        stem, tx = LOGS[code]
        log = src.read('c2-' + stem + '-tcp.log')
        readback = re.findall(r'^coalescence active RX/TX \(us\) (\d+) (\d+)$', log, re.M)
        check(readback == [('250', str(tx))] and 'Run ' + sid + ',' in log
              and 'baseline RX/TX (us) 250 0' in log
              and 'independently verified RX/TX (us) 250 0' in log
              and ('Traceback' in log) == aborted, 'coalescence readback or restore')
        config.update(rx_usec=250, tx_usec=tx)

    for i, p in enumerate(phases, 1):
        offer = meta['offer_mib_s'][i-1]
        end = as_ns(p['end']-p['start'])
        check(p['seconds'] == 60 and end > 0, 'client interval')
        x = record(sid, i, 'SMB-encrypted+NFS-' + ('8' if offer else 'free'),
                   max(60*NS, end), end, config)
        x['offered_load'] = {'nfs': '8 MiB/s' if offer else 'free'}
        x['context'].update(session_aborted=aborted, session_irq_samples=len(guard),
                            session_peak_irq_per_s=peak, irq_limit_per_s=meta['irq_limit'],
                            session_unhandled_changed=False)
        w = x['window']
        w['denominators']['client_ns'] = end
        points = src.obj(root + f'telemetry-{i}.json')
        distribution(w, [round(q['ms']*10**6) for q in points if 'ms' in q])
        w['sample_counts']['dashboard_errors'] = len(points)-w['sample_counts']['dashboard']
        if aborted:
            w['flags'].append('interrupted_session')
        if family == 'tcp':
            diag = src.obj(root + f'tcp-{i}.json')
        else:
            w['missing_reasons'].update(coalescence='no session readback', tcp='no socket probe')
        if aborted and i == len(phases):
            check(p['status'] == 'incomplete' and p['smb']['status'] == 'interrupted'
                  and end < 60*NS, 'stop evidence')
            x.update(status='guard_stop', stop_reason='heartbeat-expired')
            x['outcome'].update(censored=True, guard_events=['heartbeat-expired'])
            w['raw_deltas'].update(unverified_nfs_bytes=p['nfs_bytes'],
                                   unverified_smb_bytes=p['smb_bytes'])
            w['missing_reasons'].update(useful_bytes='unverified prefix', cpu_ns='no endpoint',
                                        counters='no endpoint', tcp='interrupted')
        else:
            check(p['status'] == 'observed' and abs(end - 60*NS) < NS, 'incomplete phase')
            observed(x, p)
            x['outcome']['guard_events'] = []
            if family == 'tcp':
                check(diag['status'] == 'observed', 'incomplete TCP')
                tcp(w, diag, p, offer)
        yield x


def daily(src, builds):
    a, b = [src.obj('duration-' + tag + '.json') for tag in ('start', 'end')]
    check(a['boot'] == b['boot'] and a['notes'] == b['notes'] == builds['r4-c0-base']['notes_sha256']
          and float(a['uptime_end']) < float(b['uptime_start']), 'boot or build changed')
    mid = lambda s: (float(s['uptime_start']) + float(s['uptime_end'])) / 2
    elapsed = as_ns(mid(b)-mid(a))
    x = record('duration', 1, 'daily-mixed', elapsed, elapsed,
               dict(driver_stage='r4', instrumentation='C0',
                    kernel_sha=builds['r4-c0-base']['zImage_sha256']))
    w = x['window']
    for port in ('eth0', 'eth1'):
        stats = differences(*(s['ports'][port]['counters'] for s in (a, b)))
        w['raw_deltas'].update({port + '_' + k: v for k, v in stats.items()})
    w['sample_counts']['snapshots'] = 2
    w['missing_reasons'].update(useful_bytes='unknown protocol mix', attribution='two snapshots')
    cpu(x, [delta(int(i), int(j)) for i, j in zip(a['cpu'].split(), b['cpu'].split())][:8])
    return x


def storage(src):
    rows = src.obj('sata-mv/r4-deltas.json', MD)
    extra = src.obj('sata-mv/performance/r4-extra.json', MD)
    check(len(rows) == len(extra) == 15, 'MD coverage')
    for r, e in zip(rows, extra):
        check((r['variant'],r['window']) == (e['variant'],e['window']), 'MD window')
        elapsed = as_ns(r['elapsed_s'])
        md = r['variant']
        x = record('md-' + md, r['window'], r['load'], 40*NS, elapsed,
                   dict(driver_stage='r4', md_profile=md+'-'+r['load'].split('-')[0],
                        sata_count=0, sata_usec=0, instrumentation='r4-storage'))
        w = x['window']
        x['context'].update(first_span_ns=as_ns(r['first_span_s']),
                            last_span_ns=as_ns(r['last_span_s']), overhang_ns=as_ns(r['overhang_s']))
        cpu(x, [r[k+'_ticks'] for k in CPU])
        raw = w['raw_deltas']
        raw.update({k: delta(0,v) for k,v in r.items() if k.startswith(('m0_', 'm1_', 'irq_', 'soft_'))
                    or k in ('md_read_sectors', 'check_kib')})
        raw.update(irq_cesa=e['irq_cesa'], md_write_sectors=e['md_write_sectors'])
        w['denominators'].update(counter_ns=elapsed, md_rw_bytes=(r['md_read_sectors'] + e['md_write_sectors'])*512,
                                 member_rw_bytes=sum(r[f'm{i}_{op}_sectors']*512
                                                     for i in (0, 1) for op in ('read','write')))
        w['sample_counts']['snapshots'] = r['samples']
        distribution(w, [v*1000 for v in e['telemetry_us']])
        w['flags'].append('partial_counter_coverage')
        w['missing_reasons']['useful_bytes'] = '40 s client does not match server samples'
        yield x


def samba(src):
    rows = src.obj('smb-server-data/r4-smb-mixed-vs-solo.json', SMB)
    for name in ('solo', 'mixed'):
        r = rows[name]
        x = record('gnutls-'+name, 1, 'SMB-encrypted-'+name, 25*NS, 25*NS,
                   dict(driver_stage='r4', instrumentation='GnuTLS-thread'))
        w = x['window']
        w['denominators'].update(global_ns=as_ns(r['global_interval_s']), client_ns=25*NS)
        w['sample_counts']['calls'] = r['bulk_calls_complete_within_deadline']
        w['metrics'].update(smb_Bps=r['smb_MiB_s']*2**20, nfs_Bps=r['nfs_MiB_s']*2**20,
                            first_read_ns=as_ns(r['first_READ_s']),
                            smb_internal_gap_ns=as_ns(r['max_internal_client_sink_gap_s']),
                            thread_median_ns=as_ns(r['bulk_call_median_thread_cpu_s']),
                            elapsed_median_ns=as_ns(r['bulk_call_median_elapsed_s']),
                            global_busy_pct=r['global_busy_pct'])
        w['raw_deltas'].update(smb_bytes=int(r['verified_smb_MiB']*2**20),
                               global_softirq_ns=round(r['global_softirq_ms']*10**6),
                               global_nfsd_ns=round(r['global_nfsd_ms']*10**6))
        w['missing_reasons'].update(cpu_ns='different global coverage', cesa='no attribution')
        if name == 'solo':
            x['outcome'].update(useful_bytes=w['raw_deltas']['smb_bytes'], integrity=True)
        else:
            w['missing_reasons']['useful_bytes'] = 'NFS rate only'
        if name == 'mixed':
            t = src.obj('smb-server-data/r4-smb-aead-worker-timing.json', SMB)
            complete = [q for q in t['bulk_calls'] if q['wholly_inside_client']]
            ns = [as_ns(q['thread_cpu_s']) for q in complete]
            check(len(ns) == 4 and median(ns) == w['metrics']['thread_median_ns']
                  and sum(ns) == as_ns(t['first_four']['thread_cpu_s']), 'GnuTLS coverage')
            x['context'].update(thread_cpu_samples_ns=ns, argument_bytes=t['bulk_message_B'],
                                elapsed_samples_ns=[as_ns(q['elapsed_s']) for q in complete],
                                excluded_calls=len(t['bulk_calls'])-len(complete))
            x['duration_ns'] = x['coverage_ns'] = as_ns(t['client_window_s'])
            w['denominators']['client_ns'] = x['coverage_ns']
            w['raw_deltas']['complete_calls_thread_ns'] = sum(ns)
            w['metrics']['thread_ms_MiB'] = sum(ns)/10**6/r['verified_smb_MiB']
        yield x


def reduce(src):
    groups = sessions()
    builds = {r['stage']: r for r in csv.DictReader(src.read('images.tsv').splitlines(), delimiter='\t')}
    refs = src.read('tools/ethernet/c-series-qualification.md', ETH)
    check(len(builds) == 4 and all(r['zImage_sha256'] in refs for r in builds.values()),
          'image hashes outside qualification')
    for sid, (_, family) in groups.items():
        if family in ('observer', 'mac', 'tcp'):
            yield from ethernet(src, sid, family, builds)
    yield daily(src, builds)
    yield from storage(src)
    yield from samba(src)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('repo', type=Path)
    parser.add_argument('--output', type=Path, help='write verified observations to a new file')
    args = parser.parse_args()
    src = Inputs(args.repo, args.archive)
    data = ''.join(json.dumps(x, sort_keys=True, allow_nan=False, separators=(',', ':'))+'\n'
                   for x in reduce(src)).encode()
    manifest = dict(split_sha256=SPLIT_SHA, observations_sha256=sha256(data).hexdigest(),
                    inputs=src.digests, license='Git references GPL-3.0-or-later, local measurements only as aggregates')
    check(manifest == json.loads((HERE / 'sources.json').read_text()), 'source or reduction digest')
    if args.output:
        with args.output.open('xb') as f:
            f.write(data)
    print('Verified', len(data.splitlines()), 'windows from', len(src.digests), 'files')


if __name__ == '__main__':
    main()
