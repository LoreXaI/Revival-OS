"""Pinned C-series acquisition joins and additive migration of physical v1 rows."""
import csv
from hashlib import sha256
from pathlib import Path

from adapters import physical
from adapters.physical import NS, check
from dataset.rules import decode, unique

HERE = Path(__file__).parent
ETH = '5ae610359aea6580335a93343b0538ef2c437ac5'
ROOT = 'docs/evidence/v1.91-rc1/smb-server-data/ethernet-c-series/'
PLAN_SHA = 'a45501de60c3ff24bf79e73db932f48f780aa51980fef82a72a0f4727b70f84e'
TABLE_SHA = {
    'native': 'af6361ec16d7c50b23bce2197425f80053e1a5ef876bd5126b6e35aab7fd3067',
    'coalescence': '61a12dea065a402606760a4aa9b94879e7378a107d4653567179f7378d5ffe61',
    'tcp': 'd316f03f0304db9b60670d6dc236310cbd68a717e2da9813e49b15225b75b1c4',
}
MANIFEST_SHA = '558be0e749ead33ab4a7b2cd693c878677f4e9b0bfb758319cd365cf8a54f820'
OFFER = (8, 0, 0, 8, 8, 0)


def verified(path, digest):
    data = path.read_bytes()
    check(sha256(data).hexdigest() == digest, f'digest of {path.name}')
    return data


def plan():
    return decode(verified(HERE/'plan.json', PLAN_SHA))


def tables():
    return {name: list(csv.DictReader(verified(HERE/'tables'/f'{name}-windows.tsv', sha)
                                      .decode().splitlines(), delimiter='\t'))
            for name, sha in TABLE_SHA.items()}


def session(code):
    return 'c2-c0-base-' + code


def check_tables(data, rows, links):
    """Match the pinned session crosswalk first. Counters only corroborate identity."""
    frozen = plan()
    old = physical.sessions()
    obs = unique(((x['session'], x['index']), x) for x in rows)
    windows = {}
    raw_names = {'smb_bytes_verified':'smb_verified_including_tail_bytes',
                 'nfs_bytes_verified':'nfs_bytes', 'mac_tx_good_frames':'good_frames_sent',
                 'c0_polls':'c0_napi_polls', 'c0_repoll_requests':'c0_napi_repoll_requests'}
    for name in ('native','coalescence'):
        for r in data[name]:
            i = int(r['window'])
            check(1 <= i <= len(OFFER) and int(r['nfs_offer']) == OFFER[i-1], 'offer')
            if name == 'native':
                sid = r['build'] + '-' + frozen['native'][r['build']]
            else:
                code, _, rx, tx = frozen['series'][r['series']]
                sid = session(code)
                check((int(r['rx_usecs']),int(r['tx_usecs'])) == (rx,tx), 'timer')
            key = sid, i
            check(key not in windows and key in obs, 'duplicate or missing acquisition')
            x, link = obs[key], links[sid][i-1]
            if name == 'coalescence':
                check((x['config']['rx_usec'], x['config']['tx_usec']) == (rx, tx), 'readback')
            check(x['coverage_ns'] == link['duration_ns'] and link['window'] == i
                  and link['nominal_s'] == int(r['elapsed_s']) == 60, 'interval')
            check(x['status']=='success' and not x['context']['session_aborted']
                  and r['build']==sid.rsplit('-',1)[0] and r['smb_status']=='bench_cutoff'
                  and str(x['context']['cold_start']) == r['cold_start'], 'acquisition')
            w = x['window']
            for metric in (*raw_names,'c0_irq_handled','c0_irq_none','c0_poll_without_work',
                           'c0_rx_processed','c0_rx_refilled','c0_rx_refill_failed',
                           'rx_discard','md_read_sectors','c0_tx_reclaimed'):
                check(w['raw_deltas'][raw_names.get(metric,metric)] == int(r[metric]), metric)
            for k, field in [('dashboard_count','dashboard'),('dashboard_errors','dashboard_errors')]:
                check(w['sample_counts'][field] == int(r[k]), k)
            check(round(float(r['smb_max_pause_s'])*NS) == w['metrics']['smb_pause_ns'], 'pause')
            windows[key] = r
    streams = unique(((r['series'],int(r['window']),r['service']),r) for r in data['tcp'])
    matches = flows = 0
    for (sid,i), window in windows.items():
        matches += sid in old
        if 'series' not in window:
            continue
        w = obs[sid,i]['window']
        for svc in ('smb','nfs'):
            r = streams.pop((window['series'],i,svc),None)
            check(r and all(r[k]==window[k] for k in ('nfs_offer','rx_usecs','tx_usecs')), 'TCP pair')
            prefix = 'tcp_' + svc
            check(w['denominators'][prefix+'_ns'] == int(r['elapsed_us'])*1000, 'TCP interval')
            for k in ('bytes_sent','bytes_retrans','total_retrans'):
                check(w['raw_deltas'][prefix+'_'+k] == int(r[k]), 'TCP delta')
            flows += 1
    check((len(windows), matches, flows, len(streams)) == (60,42,84,0), 'TSV coverage')
    return dict(native=len(data['native']),coalescence=len(data['coalescence']),
                tcp=flows,duplicate_windows=matches,new_complete=len(windows)-matches)


def additions():
    manifest = decode(verified(HERE/'sources.json', MANIFEST_SHA))
    check(manifest['commit']==ETH and manifest['plan_sha256']==PLAN_SHA
          and manifest['tables']==TABLE_SHA, 'source revision')
    data = verified(HERE/'additions.jsonl',manifest['additions_sha256'])
    rows = [decode(l) for l in data.splitlines()]
    originals = physical.observations()
    for intervals in manifest['intervals'].values():
        end = 0
        for i, interval in enumerate(intervals, 1):
            # Durations and relative starts are rounded to the closest ns separately.
            check(interval['start_offset_ns'] >= end - 1 and interval['window'] == i
                  and interval['duration_ns'] > 0, 'interval order')
            end = interval['start_offset_ns'] + interval['duration_ns']
    check_tables(tables(), originals + rows, manifest['intervals'])
    check(len(rows)==23 and not ({r['session'] for r in rows} & set(physical.sessions())), 'extension')
    for x in rows:
        sid, i = x['session'], x['index']
        interval = manifest['intervals'][sid][i-1]
        check(interval['duration_ns']==x['coverage_ns'] and i==interval['window'], 'new interval')
    return rows


def add_physical(campaign):
    """Retain all 76 frozen rows and append five later TCP sessions, including stops."""
    physical.add_physical(campaign)
    for x in additions():
        scenario = dict(family_id='physical-tcp',workload=x['load'],arrival_model='observed_aggregate',
                        duration_ns=x['duration_ns'],hardware_revision='TS-419P+ 88F6282',
                        topology={'cores':1},offered_load=x['offered_load'])
        run = dict(source_kind='physical',session_id=x['session'],split='validation',
                   replica=x['index'],status=x['status'],stop_reason=x.get('stop_reason'),
                   coverage_ns=x['coverage_ns'],formula_version='physical-1.1',
                   assumptions=dict(source='adapters/k5_ethernet/sources.json',
                                    window=x['index'],**x['context']))
        window = dict(x['window'],window_id='w0',start_ns=0,end_ns=x['coverage_ns'])
        campaign.add(scenario,x['config'],run,[window],[x['outcome']])
