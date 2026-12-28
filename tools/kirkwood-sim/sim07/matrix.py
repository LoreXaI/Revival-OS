"""Finite scenario design. No training, network or out-of-tree input."""
from dataclasses import replace
from itertools import product
from .model import Case, simulate, MIB
from .storage import PROFILES

# Contrasts against the corresponding control, not replicates.
FAMILIES = {
    'ram': {},
    'nfs-same': dict(rival='nfs',other_port='GE0'),
    'nfs-other': dict(rival='nfs'),
    'nfs-paced': dict(rival='nfs',rate=8),
    'https': dict(rival='https'),
    'rx2': dict(rival='rx',rate=2),
    'rx-free': dict(rival='rx'),
    'ram-check': dict(disk='ram-raid1-check'),
    'raid': dict(disk='raid1'),
    'raid-check': dict(disk='raid1-check'),
    'raid-nfs': dict(disk='raid1',rival='nfs'),
    'raid-mixed': dict(disk='raid1-check',rival='nfs'),
}


def design():
    for name, cfg in FAMILIES.items():
        for variant, cap in product(['low','base','high'], ['smb1','smb8']):
            yield name, Case(cap, variant=variant, **cfg)
    for cap in ('smb1','smb8'):
        base = Case(cap)
        for disk in PROFILES:
            if disk.startswith('raid5'):
                yield disk, replace(base, disk=disk)
        yield 'wake', replace(base,disk='raid1',wake_us=6500000)
        yield 'recovery', replace(base,recovery_us=200000)
        for idle in ('off','early','p3'):
            yield 'system-'+idle, replace(base,idle=idle)
        for delta in (0, 500000, 1350000):
            yield 'dashboard-'+str(delta), replace(base,dashboard_us=100000,phase_us=delta)
        for rival in ('','rx'):
            label = 'rx' if rival else 'solo'
            yield 'cache-'+label, replace(base,rival=rival,cache_penalty_pct=25)
            yield 'ack2-'+label, replace(base,rival=rival,ack_every=2)
            yield 'quantum-'+label, replace(base,rival=rival,quantum_us=10000)
    for primary in ('rx','tx'):
        for variant in ('low','base','high'):
            yield 'ports', Case(primary,16,primary,variant=variant)
            yield 'one', Case(primary,16,variant=variant)
    yield 'serial', Case('rx',16,'rx',serial_rx=True)


def evaluate(item):
    label,c = item
    sim = simulate(c, detail=True)
    s, r, m = sim['primary'], sim.get('rival'), sim['md']
    wait = sim['primary_wait_us']
    # Disjoint elapsed-time decomposition on the primary dependency path.
    cpu_queue = sum(wait.get(k,0) for k in ('irq','deferred','napi','task'))
    path = dict(cpu=sim['actor_us']['primary'], run_queue=cpu_queue, delay=wait.get('delay',0),
                device_queue=sum(wait.values())-wait.get('delay',0)-cpu_queue, **sim['primary_service_us'])
    if sum(path.values()) != sim['duration_us']:
        raise ValueError('incomplete path')
    return dict(label=label, case=sim['case'], busy_pct=sim['busy_pct'], duration_us=sim['duration_us'],
                path_us=path, switches=sim['switches'], cpu_by_actor_us=sim['actor_us'],
                cpu_by_context_us=sim['context_us'], completed=sim['completed'],
                service=s, rival=r, md=m)


def compare(rows):
    index = {(r['label'],r['case']['variant'],r['case']['primary']): r for r in rows}
    pairs = []
    for family, variant in product(FAMILIES, ('low','base','high')):
        a, b = [index[family,variant,'smb'+cap] for cap in '81']
        def pct(k, field):
            if not a[k] or not b[k]:
                return None
            v, w = a[k][field], b[k][field]
            return round(100*(w/v-1),3) if v and w is not None else None
        pairs.append(dict(family=family, variant=variant, rate_pct=pct('service','MiB_s'),
                          max_gap_pct=pct('service','max_gap_us'),
                          rival_progress_pct=pct('rival','bytes_at_2s'),
                          md_progress_pct=pct('md','bytes_at_2s'),
                          pauses=[r['service']['pauses_ge500ms'] for r in (a,b)]))
    return pairs


def run(jobs=1):
    if jobs == 1:
        rows = list(map(evaluate,design()))
    else:
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(jobs) as pool:
            rows = list(pool.map(evaluate, design()))
    return dict(schema='sim07-sweep-v1', fit=False, cases=rows, contrasts_8_to_1=compare(rows))


if __name__ == '__main__':
    import json, argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--jobs',type=int,default=1)
    args = parser.parse_args()
    print(json.dumps(run(args.jobs), indent=2, sort_keys=True))
