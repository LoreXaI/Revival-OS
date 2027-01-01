"""Replay the two H3 RC2 idle windows as a separate Kirkwood Campaign."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

from dataset import Campaign, decode, validate
from diagv3.observations import render, source
from diagv3.timing import check
from txreclaim01.observed.reduce import git

RC2 = '000730d7a9350ee7f023176b7795a3905afd71fd'
HIST = '9631e2c27a49d1c1ab11ed4c15f1ef25c1a11441'
P1 = '67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa'
VIEWS = ('closed', 'open')
DEST = Path(__file__).resolve().parents[2]/'wiki/docs/testing/evidence/sim09/rc2-v1'


def standby(disks):
    result = {}
    previous = None
    for name in ('closed', 'between_windows', 'open'):
        d = disks[name]
        start, end = d['health_begin'], d['health_end']
        check(previous is None or start == previous, 'discontinuous Health edges')
        previous = end
        check(d['complete_block_stats_unchanged'] and
              set(d['block']) == {'md', 'rd0', 'rd1'} and
              all(not any(row.values()) for row in d['block'].values()) and
              d['nfs'] == {'reads': 0, 'writes': 0}, 'storage activity')
        probes = []
        for role in (0, 1):
            a, b = start['members'][role], end['members'][role]
            check(a['role'] == b['role'] == role and
                  a['power_state'] == b['power_state'] == 'standby', 'role or power')
            delta = {key: b[key]-a[key] for key in
                     ('power_probes', 'smart_attempts', 'smart_acquisitions', 'observed_wakes')}
            delta['wakes'] = delta.pop('observed_wakes')
            check(delta == d['power_by_role'][role] and delta['power_probes'] >= 0 and
                  not any(delta[k] for k in ('wakes','smart_attempts','smart_acquisitions')) and
                  a['sampled_uptime_seconds'] == b['sampled_uptime_seconds'], 'disk event')
            probes.append(delta['power_probes'])
        result[name] = probes
    return result


def read():
    pins = {}
    def get(name):
        return source('opt-03/cpu-rc2-v1/'+name+'.json', pins, RC2)
    samples = get('samples')
    check(sha256(samples).hexdigest() == 'a27a54c90f80bc3716517e978860ffc124bb472092cadfe65e8e9832f446a1ce', 'samples')
    code = git(RC2, 'tools/hr-softirq-01/idle_cpu.py', pins)
    with tempfile.TemporaryDirectory() as work:
        path = Path(work)/'samples.json'
        path.write_bytes(samples)
        raw = subprocess.check_output([sys.executable, '-I', '-B', '-c', code.decode(), path])
    check(raw == get('report'), 'CPU replay')
    data = decode(raw)
    ids = decode(get('sources'))
    check(ids['p1_sha256'] == P1 and data['ordinary_windows'] == 2, 'RC2 pair')
    prior = decode(source('sim09/v1/idle.json', pins, HIST))['raw']
    check((prior['busy_ticks'], prior['total_ticks']) == (692, 12045), 'historical edition')
    disks = decode(get('disks'))
    return data['ordinary'], disks, prior, pins


def build(rows, disks, prior):
    probes = standby(disks)
    campaign = Campaign()
    profiles = {}
    for key in VIEWS:
        row = rows[key]
        span = row['elapsed_cs'] * 10_000_000
        windows = []
        t = 0
        for i, d in enumerate(row['intervals']):
            end = t + d['elapsed_cs'] * 10_000_000
            windows.append(dict(window_id=f'w{i}', start_ns=t, end_ns=end,
                raw_deltas=dict(tasks=d['tasks'], **{k+'_ticks':v for k,v in d['ticks'].items()}),
                metrics=dict(busy_pct=d['busy_pct'], iowait_pct=d['iowait_pct']),
                flags=['aggregate']))
            t = end
        check(t == span and len(windows) == 4, 'window coverage')
        view = 'overview' if key == 'open' else 'closed'
        campaign.add(
            dict(family_id='h3-idle-rc2', workload='idle-'+view,
                 hardware_revision='TS-419P+ 88F6282', topology={'cores': 1},
                 offered_load={}, arrival_model='observed_aggregate', duration_ns=span),
            dict(driver_stage='H3', instrumentation='proc-stat'),
            dict(source_kind='physical', session_id='h3-rc2-idle-01', split='train', replica=0,
                 status='success', coverage_ns=span, formula_version='h3-rc2-1',
                 assumptions=dict(source=RC2+':wiki/docs/testing/evidence/opt-03/cpu-rc2-v1/samples.json',
                                  window='ordinary/'+key, p1=P1, view=view, operator_confirmed=True, standby=True,
                                  fit_allowed=False, power_probes_by_role=probes[key])),
            windows, [dict(censored=False)])
        profiles[view] = dict(row, tasks_per_s=round(row['tasks']*100/row['elapsed_cs'], 4),
            dashboard_connections_at_edges=disks[key]['dashboard_connections_at_edges'])
    def points(a,b):
        return round(100*(a['busy_ticks']/a['total_ticks']-b['busy_ticks']/b['total_ticks']), 6)
    return campaign, dict(release='1.91-rc2', p1=P1, views=profiles,
        historical_sim09_closed={k:prior[k] for k in ('busy_ticks','total_ticks','busy_pct')},
        overview_minus_closed_pp=points(rows['open'], rows['closed']),
        closed_minus_sim09_pp=points(rows['closed'], prior),
        power_probes_by_role=probes, wakes=0, smart_attempts=0, smart_acquisitions=0,
        block_io=0, nfs_reads_writes=0, cpu_cycles=None, fit_allowed=False, causal=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--out', type=Path)
    mode.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rows, disks, prior, pins = read()
    campaign, profile = build(rows, disks, prior)
    code = subprocess.check_output(['git','log','-1','--format=%H','--','h3rc2.py'], text=True).strip()
    if not code:
        code = subprocess.check_output(["git","rev-parse","HEAD"], text=True).strip()
    dirty = bool(subprocess.check_output(['git','status','--porcelain','--','h3rc2.py','dataset']))
    with tempfile.TemporaryDirectory() as temp:
        dest = args.out or Path(temp)
        if args.out:
            dest.mkdir()
        meta = campaign.write(dest/'dataset', git_sha=code, dirty=dirty,
            source_refs=[dict(path=k, sha256=v) for k,v in sorted(pins.items())],
            license='GPL-3.0-or-later')
        check(validate(dest/'dataset') == meta, 'dataset round trip')
        report = render(dict(profile, dataset_id=meta['dataset_id'], sources=pins))
        if args.verify:
            check(report == (DEST/'idle.json').read_bytes(), 'profile replay')
        else:
            (dest/'idle.json').write_bytes(report)
        print(meta['dataset_id'], profile['overview_minus_closed_pp'], profile['closed_minus_sim09_pp'])


if __name__ == '__main__':
    main()
