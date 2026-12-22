# SPDX-License-Identifier: GPL-3.0-or-later
"""Prospective SYS-01 H3 replay. One CPU, ordered sink releases, independent HTTPS.

No observations from the target image. Inputs are immutable historical bundles.
The shapes are workload templates, not estimates of isolated subsystem costs.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean, median

from eth06.observer.sweep import Clock, Slice
from eth06.observer import finalists as f
from eth06.observer.cumulative import session

MS = 1_000_000
SEC = 1000*MS
SOURCE = '2f7650215f57a20d818c87533844cbf59f43650d'
IDLE = '5124d1e3008f6d7a087f01ea777a6582eb8bc0de5aa8bb5872dd878dc2346b6d'
CLOCK = 'de1c6f4d50b6c38198ce1e29e79317b140812c96585ede9dc92a09f60c2f2a60'
TARGET = 'F1111'
PATHS = {'00': 'stock', '10': 'direct', '11': 'both'}
ARMS = tuple('F'+s+c+t for s in PATHS for c in '01' for t in '01')
# Coupled stresses. Values are assumptions, not estimated coefficients.
def profile(worker, envelope, stack, web, periodic, birth, pressure=0, stall=0):
    return dict(worker_pct=worker, envelope_pct=envelope, stack_ms_per_8mib=stack,
                https_cpu_pct=web, background_pct=periodic, birth_us=birth,
                pressure_ms_per_8mib=pressure, stall_ms_per_8mib=stall)


SCENARIOS = dict(central=profile(100, 100, 150, 30, 100, 1000),
                 low=profile(98, 95, 100, 15, 50, 0),
                 high=profile(102, 105, 200, 50, 150, 3000),
                 pressure=profile(100, 100, 150, 30, 100, 1000, 30, 50))
OFFSETS = [150, 15150]
# GET 1, GETs 2..5 and the whole run are nested.
METRICS = ('elapsed_ms active_mib_s throughput_mib_s first_get_ms steady_get_ms '
           'max_first_gap_ms max_steady_gap_ms worker_ms_per_get worker_cpu_ms_mib '
           'worker_first_ms worker_steady_ms_per_get global_busy_ms global_window_ms '
           'cpu_global_ms_per_mib global_tasks available_delta_kib worker_rss_after_kib '
           'thermal_checks https_first_ms https_next_ms https_mean_ms').split()


def inputs(evidence):
    root = evidence/'eth06'
    f.pinned(Path(__file__).resolve().parents[3]/'core/clock.py', CLOCK)
    validation = f.replay(evidence)
    worker = f.bundle(root, 'worker-five-v1', f.transfer.WORKER)[1]
    reuse = f.bundle(root, 'socket-five-v1', f.SOCKET)[1]
    web = f.bundle(root, 'web-f3-v1', f.WEB)[1]['observations.json']
    idle = json.loads(f.pinned(root/'resume-v2/idle-review.json', IDLE))['standby']['quiet_and_tail']
    paths = {}
    for arm in PATHS.values():
        group = worker if arm == 'stock' else reuse
        series = []
        for r, custody in zip(group['observations.json'], group['custody.json']['rows'], strict=True):
            if custody['arm'] != arm or custody['epoch'] != 'R3':
                continue
            measured = session.measure(5, r['boundaries'], r['spans'])
            metrics = group['secondary.json']['metrics']
            idx = r['pair']-1
            bracket = metrics['global_window_ticks'][arm]['raw'][idx]*10*MS
            extra = bracket-measured['cumulative']['elapsed_ns']
            f.check(extra > 0, 'non-enclosing historical bracket')
            series.append(dict(pair=idx+1, sha256=r['manifest_sha256'],
                               worker=[x['worker_ms']*MS for x in measured['per_get']],
                               rss=metrics['worker_rss_after_kib'][arm]['raw'][idx],
                               duration=measured['get_elapsed_ns'], extra=extra,
                               gaps=measured['inter_get_ns']))
        f.check([r['pair'] for r in series] == list(range(3 if arm == 'stock' else 1, 7)),
                'need complete R3 series')
        paths[arm] = series
    return dict(paths=paths, web=web, idle=idle, sources=dict(**validation['sources'],
                                                            clock=CLOCK, idle_review=IDLE))


def parts(total, count):
    return [total*(i+1)//count-total*i//count for i in range(count)]


def trial(data, scenario, arm, index):
    if arm not in ARMS or scenario not in SCENARIOS or index not in range(6):
        raise ValueError('outside prospective design')
    p = SCENARIOS[scenario]
    path = PATHS[arm[1:3]]
    cgi, fan = map(int, arm[-2:])
    # All ablations share the same nuisance timeline. Only four stock R3
    # blocks exist. Interpolate no fake pair: use their per-position mean.
    base = data['paths']['both'][index]
    vectors = data['paths'][path]
    if path == 'stock':
        vector = [round(mean(v['worker'][j] for v in vectors)) for j in range(5)]
        rss = round(mean(v['rss'] for v in vectors))
    else:
        vector, rss = vectors[index]['worker'], vectors[index]['rss']
    workers = [t*p['worker_pct']//100 for t in vector]
    shape = data['web'][index%4]
    web = next(r for r in data['web'] if r['pair'] == index%2+1 and
               r['variant'] == ('candidate' if cgi else 'stock'))
    start = base['extra']//2
    tail = base['extra']-start
    clock = Clock()
    counts = Counter()
    task_count = 0
    deliveries, starts, replies = [], [], []
    phase = (2*index+1)
    scale = p['background_pct']
    # One FIFO core, split long jobs to provide opportunities for dispatch.
    def cpu(name, amount, callback):
        chunks = parts(amount, max(1, (amount+20*MS-1)//(20*MS)))
        def step(i):
            def after():
                if i+1 == len(chunks):
                    callback()
                else:
                    step(i+1)
            clock.submit(name, 'task', lambda: Slice(chunks[i], 0, after))
        step(0)

    def cycle(name, period, offset, births, fixed_ns=0, sleep=False):
        def release():
            nonlocal task_count
            now = clock.now
            n = births
            if name == 'thermal':
                if now//SEC-last_check[0] >= 5:
                    last_check[0] = now//SEC
                    counts['thermal_checks'] += 1
                    n = 31-9*fan
                else:
                    n = 15-3*fan
            counts[name] += 1
            task_count += n
            cost = fixed_ns*scale//100+n*p['birth_us']*1000
            def again():
                due = clock.now+period if sleep else max(now+period, clock.now)
                clock.at(due, name, release)
            cpu(name, cost, again)
        clock.at(offset % period, name, release)

    last_check = [-10]
    # Standby idle aggregate is a scale for otherwise unclassified service.
    # Reserve half for explicit periodic work, never add the full idle cost.
    idle = data['idle']
    cycle('ambient', SEC, phase*SEC//12, 0, idle['busy_ticks']*10*MS//22)
    cycle('health', 4*SEC, start+phase*SEC//3, 0, 78*MS)
    cycle('irq_watch', SEC, start+SEC//2, 0, 2500*1000)
    cycle('auto_web', 2*SEC, phase*SEC//6, 36, sleep=True)
    cycle('thermal', 4500*MS, phase*375*MS, 0, sleep=True)
    cycle('supervisor', 15*SEC, phase*1250*MS, 69, sleep=True)
    cycle('storage', 30*SEC, phase*2500*MS, 110)
    cycle('cron', 60*SEC, phase*5000*MS, 144)

    # F3 latency is a minimum envelope, **not** charged as CPU time.
    # Only the assumed CPU share competes with SMB. Its progress is spread
    # across four milestones with a release floor for the independent waits.
    def request(i):
        nonlocal task_count
        at = clock.now
        task_count += 3 if cgi else 30
        limit = round(web['https'][i]['latency_ms']*MS)*p['envelope_pct']//100
        demand = parts(limit*p['https_cpu_pct']//100, 4)
        def step(k):
            def resume():
                if k == 3:
                    replies.append((at, clock.now))
                else:
                    step(k+1)
            def end():
                clock.at(max(clock.now, at+limit*(k+1)//4), 'https-ready', resume)
            cpu('https', demand[k], end)
        step(0)
    for i, offset in enumerate(OFFSETS):
        clock.at(start+offset*MS, 'https', lambda i=i: request(i))

    # Two 8 MiB responses often arrive in a burst. Preserve their order
    # and F3 relative sink spacing, with one shared readiness barrier for
    # each batch (16,16,17 MiB). Link and TCP delays are already in the
    # empirical envelope. Additional pressure may defer the next batch.
    def get(i):
        starts.append(clock.now)
        completions = []
        times = [round(x*MS) for x in shape['sink_intervals_ms'][i]]
        total = base['duration'][i]*p['envelope_pct']//100
        ends = [total*sum(times[:k+1])//sum(times) for k in range(7)]
        def batch(j):
            left, right = (0, 2, 4)[j], (2, 4, 7)[j]
            size = (16, 16, 17)[j]
            worker = workers[i]*(16*j+size)//49-workers[i]*(16*j)//49
            stack = p['stack_ms_per_8mib']*MS*size//8
            pressure = p['pressure_ms_per_8mib']*MS*size//8
            stall = p['stall_ms_per_8mib']*MS*size//8
            origin = clock.now
            before = ends[left-1] if left else 0
            def deliver(k):
                completions.append(clock.now)
                if k+1 < right:
                    clock.at(clock.now+ends[k+1]-ends[k], 'sink', lambda: deliver(k+1))
                elif j < 2:
                    batch(j+1)
                else:
                    deliveries.append(completions)
                    if i < 4:
                        clock.at(clock.now+base['gaps'][i], 'GET', lambda: get(i+1))
                    else:
                        clock.at(clock.now+tail, 'bracket', finish)
            def ready():
                deadline = origin+ends[left]-before
                clock.at(max(clock.now, deadline)+stall, 'sink', lambda: deliver(left))
            def stack_done():
                if pressure:
                    cpu('pressure', pressure, ready)
                else:
                    ready()
            cpu('worker', worker, lambda: cpu('stack_proxy', stack, stack_done))
        batch(0)

    def finish():
        clock.stopped = 'bracket'
    clock.at(start, 'GET', lambda: get(0))
    clock.run(90*SEC)
    f.check(clock.stopped == 'bracket' and len(replies) == 2 and len(deliveries) == 5,
            'censored session')
    used = Counter()
    for name, _, _, cost in clock.jobs:
        used[name] += cost
    if clock.current:
        used[clock.current.name] += clock.current.used
    busy = sum(used.values())
    f.check(used['worker'] == sum(workers) and busy+clock.totals['idle'] == clock.now,
            'single CPU')
    elapsed = deliveries[-1][-1]-start
    active = [d[-1]-s for d,s in zip(deliveries, starts)]
    gaps = [[(b-a)/MS for a,b in zip([s]+d, d)] for d,s in zip(deliveries, starts)]
    https = [(b-a)/MS for a,b in replies]
    return dict(index=index+1, phase_twelfths=phase, worker_ms_per_get=sum(workers)/5/MS,
                worker_cpu_ms_mib=sum(workers)/245/MS, worker_first_ms=workers[0]/MS,
                worker_steady_ms_per_get=sum(workers[1:])/4/MS,
                global_busy_ms=busy/MS, global_window_ms=clock.now/MS, global_tasks=task_count,
                cpu_global_ms_per_mib=busy/245/MS, cpu_ms={k:v/MS for k,v in used.items()},
                throughput_mib_s=245*SEC/elapsed, active_mib_s=245*SEC/sum(active),
                elapsed_ms=elapsed/MS, first_get_ms=active[0]/MS, steady_get_ms=mean(active[1:])/MS,
                max_first_gap_ms=max(gaps[0]), max_steady_gap_ms=max(map(max,gaps[1:])),
                get_ms=[x/MS for x in active], sink_intervals_ms=gaps,
                get_start_ms=[(t-start)/MS for t in starts], https_ms=https,
                https_first_ms=https[0], https_next_ms=https[1], https_mean_ms=mean(https),
                https_get=[[i+1 for i,(s,d) in enumerate(zip(starts, deliveries))
                            if s < b and a < d[-1]] for a,b in replies],
                periodic=dict(counts), thermal_checks=counts['thermal_checks'],
                available_delta_kib=shape['measures']['available_delta_kib'],
                worker_rss_after_kib=rss)


def stats(values):
    return dict(min=min(values), median=median(values), mean=mean(values), max=max(values))


def summarize(rows):
    f.check(len(rows) == 6 and [r['index'] for r in rows] == list(range(1, 7)), 'six shapes')
    out = {k: stats([r[k] for r in rows]) for k in METRICS}
    out['https_ms'] = stats([x for r in rows for x in r['https_ms']])
    return out


# Directions below always mean with minus without. The last two form
# difference-in-differences, paired at each synthetic shape, not hardware.
CONTRASTS = {
    'direct_on_stock': ('F1000', 'F0000'),
    'reuse_on_direct': ('F1111', 'F1011'),
    'cgi_on_D': ('F1111', 'F1101'),
    'fan_on_D': ('F1111', 'F1110'),
    'combined_vs_reference': ('F1111', 'F0000'),
    'cgi_x_fan_on_D': ('F1111', 'F1101', 'F1110', 'F1100'),
    'cgi_x_D_no_fan': ('F1110', 'F1100', 'F0010', 'F0000'),
}
CONTRAST_METRICS = ('throughput_mib_s', 'global_busy_ms', 'worker_ms_per_get',
                    'https_mean_ms', 'max_steady_gap_ms', 'global_tasks')


def contrast(table, arms):
    out = {}
    for key in CONTRAST_METRICS:
        values = []
        for i in range(6):
            v = [table[arm]['sessions'][i][key] for arm in arms]
            effect = v[0]-v[1]
            if len(v) == 4:
                effect -= v[2]-v[3]
            values.append(round(effect, 6))
        out[key] = dict(**stats(values), negative=sum(v < 0 for v in values),
                        positive=sum(v > 0 for v in values))
    return out


def _compact(value):
    if isinstance(value, dict):
        return {k: _compact(v) for k,v in value.items()}
    if isinstance(value, list):
        return [_compact(v) for v in value]
    if isinstance(value, float):
        return round(value, 6)
    return value


def replay(evidence):
    data = inputs(evidence)
    results, effects = {}, {}
    for scenario in SCENARIOS:
        table = {}
        for arm in ARMS:
            rows = [trial(data, scenario, arm, i) for i in range(6)]
            table[arm] = dict(sessions=rows, summary=summarize(rows))
        results[scenario] = table
        effects[scenario] = {name: contrast(table, arms) for name, arms in CONTRASTS.items()}
    bands = {key: stats([table[TARGET]['summary'][key]['mean'] for table in results.values()])
             for key in METRICS}
    bands['https_ms'] = stats([table[TARGET]['summary']['https_ms']['median']
                               for table in results.values()])
    return _compact(dict(
        schema='sys01-finalists-forecast-v1', historical_commit=SOURCE,
        sources=data['sources'], profile_identity=f.PROFILE,
        target=TARGET, primary='central', fit_allowed=False, promotion=None,
        design=dict(
            hardware='TS-419P+ H3, experimental p1, standby, R3 guards, no S55 switch',
            profile='six independent sessions, each 5 x 49 MiB encrypted SMB RAM on one worker',
            native_sha256='7e680214b3b5cce273c1314e0d0f0ef6524791a2b12a40b7f29d85b5be0244b3',
            listener_sha256='1a9a4dcee3c79644c1ce8676482a11849913f1dd3f434aac61b4f32ff5cb6300',
            identity='declared tx.so on p1 and isolated tx.so in RAM, internal 120 KiB',
            endpoint='/api/telemetry', query='', http='1.1', tls='1.3', separate_connections=True,
            offsets_ms=OFFSETS, arm_prefix='F', arm_bits=f.PROFILE['features'],
            excluded='reuse without direct has no matched H3 R3 template',
            read_mib=[8,8,8,8,8,8,1], batching_mib=[16,16,17],
            pairing='shape indices are scenarios only, no match to future acquisition order',
            sessions=[dict(index=i+1, socket_pair=i+1, socket_both_manifest=both['sha256'],
                           socket_direct_manifest=data['paths']['direct'][i]['sha256'],
                           f3_shape_position=i%4+1, f3_https_pair=i%2+1)
                      for i,both in enumerate(data['paths']['both'])],
            stock_r3_pairs=[3,4,5,6], contrast_arms=CONTRASTS,
            direction='first minus second; if four arms subtract third minus fourth',
            intervals='min/median/mean/max over six scenarios, HTTPS pooled over twelve requests',
            bands='range of scenario means except HTTPS pooled medians; no probabilities or CI'),
        assumptions=dict(
            cost_bundles=SCENARIOS,
            worker='R3 user+system 100 Hz between samples, gaps included. Absolute five-cost vectors '
                   'from socket-five direct or both, stock per-position mean of four worker-five R3. '
                   'The combined worker in central copies the both baseline. No extrapolated saving.',
            foreground='Shared both wall envelope and four gaps for all variants per shape. Each batch '
                       'waits for its first nominal sink and CPU work, whichever is later. Other sinks '
                       'follow F3 relative spacing. Includes historical TCP and link delays implicitly.',
            global_window='Both outer ticks minus elapsed split equally before and after the GETs. '
                          'Counts single-core service including partial jobs in this wider bracket.',
            scheduler='SIM-05 FIFO tasks in <=20 ms quanta. No CPU overlap. Periodic work, SMB '
                      'and HTTPS share service. Independent deadlines may absorb waiting.',
            periodic='Staggered phases. Web 36 tasks, sleep 2s. Supervisor 69, sleep 15s. '
                     'Thermal sleep 4.5s, full check after 5 integer uptime seconds. '
                     'Full 31 to 22 tasks, short 15 to 12. Hypothetical 0/1/3 ms per task '
                     'including three or nine avoided births. Storage 110 tasks/30s, cron 144/60s.',
            guard='Health 78 ms/4s, IRQ watcher 2.5 ms/1s, scaled. Persistent C processes.',
            ambient='Half of the standby idle 11s reference as recurring CPU, plus explicit jobs. '
                    'Partition and task counts are assumptions. No process attribution.',
            https='Paired F3 stock-Samba latency per route as release floor, not CPU. Assumed '
                  'share competes on four milestones. Task proxy 30 shell or 3 C per request. '
                  'Global tasks omit unclassified jobs. Thermal, CGI CPU shares unobserved.',
            memory='RSS after from R3, available delta is unpaired F3 endpoint carry-over independent '
                   'of treatment. Neither predicts peak memory. Pressure adds CPU and serialized '
                   'delay per 8 MiB, unrelated to available bytes. No swap or faults modeled.',
            limitations='No explicit TCP, IRQ scheduling, HTTPS errors, disk wakes, thermal feedback, '
                        'coefficient learning or probabilistic inference. All runs assume completion. '
                        'Ablations probe timing interaction only. No causal inference from replays.'),
        scenarios=results, contrasts=effects, scenario_bands=bands))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('evidence', type=Path)
    args = parser.parse_args()
    print(json.dumps(replay(args.evidence), sort_keys=True, separators=(',', ':'), allow_nan=False))
