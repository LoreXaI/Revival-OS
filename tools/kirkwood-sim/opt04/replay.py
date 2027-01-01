#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""OPT-04. UP replay, ns. Never infer exec from creation alone."""
from collections import defaultdict
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
REV = '0e5b5064e5a1bcd48c7fad2f4c060167e79d7d52'
OLD = 'dc4bdf7b458dc0057e8beb51333e22f0b50993fa'
P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
INPUTS = ['opt-03/idle-v1/idle.json', 'opt-03/lcd-v1/runs.json', 'hr-softirq-01/v2/ge0.json']
PINS = {
    'opt-03/idle-v1/thermal.json': '516cd3308fddf53410aa28980cf6a7bf801e11cad37a66958c319fc340cdaa3a',
    'opt-03/idle-v1/fork.json': 'b8c47703e2658a162c15ba69ebf835e3a2ac8c40121af45f00a5f11a25e128f6',
    'raid1-bbl-02/phy-v1/services.json': 'c7ccc8b1ba839f126418791f665f7e648a161288102f9d09fc8697f5d7ccb589',
}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def git(*args):
    return subprocess.check_output(['git', *args], cwd=HERE.parents[2])


def continuity():
    """Compare code at two references. This is not a binary or command attestation."""
    names = ['thermal-autonomy/stable/fan-sensors.sh', 'thermal-autonomy/stable/thermal-checkpoint.sh',
             'full-system/revival-state', 'full-system/storage-policy/storage-settings.sh']
    sources = {}
    for rev in (OLD, REV):
        def read(name):
            return git('show', rev + ':buildroot/' + name)
        files = {name: read(name) for name in names}
        directory = 'full-system/storage-health-native/'
        health = read(directory + 'health.c')
        for func in ('run', 'fingerprint', 'load_policy', 'probe', 'observe', 'sample', 'account'):
            start = health.index(b' ' + func.encode() + b'(') if func != 'probe' else health.index(b'*probe(')
            files['health.c/' + func] = health[start:health.index(b'\n}', start) + 2]
        pin = next(line for line in read(directory + 'generate.py').splitlines() if b'"health-policy.sh"' in line)
        files['health-policy.sh'] = pin.split(b'"')[-2]
        sources[rev] = files
    require(sources[OLD] == sources[REV], 'review source delta')
    return dict(from_revision=OLD, unchanged=sorted(files), policy_expected_sha256=files['health-policy.sh'].decode())


def h3(services):
    data = services['final']
    close = data['closed']
    require(data['p1'] == P1 and close['standby'] and close['guards_ok'] and close['block_io_zero']
            and close['operator_confirmed'] and close['view'] == 'closed', 'invalid reference')
    require(data['cpu_order'] == 'user nice system idle iowait irq softirq steal'.split(), 'CPU order')
    def diff(a, b):
        delta = [y-x for x, y in zip(a['cpu'], b['cpu'], strict=True)]
        require(len(delta) == 8 and min(delta) >= 0 and sum(delta) > 0, 'counter')
        work = sum(delta)-delta[3]-delta[4]
        return dict(elapsed_cs=b['uptime_cs']-a['uptime_cs'], busy=work, ticks=sum(delta),
                    busy_pct=round(100*work/sum(delta), 6), births=b['processes']-a['processes'])
    edges = close['edges']
    require(len(edges) == 5, 'edges')
    return dict(p1=P1, source=data['source'], closed=diff(edges[0], edges[-1]),
                slices=[diff(a,b) for a,b in zip(edges, edges[1:])])


def partition(groups, universe):
    members = [i for indexes in groups.values() for i in indexes]
    require(sorted(members) == sorted(universe) and len(set(members)) == len(members), 'overlap or omission')


def policy_groups(ch, k):
    # Shell shapes, not argv. A leaf may run as an applet without an exec.
    uid, read, cut, second, ls, awk, cat, printf, cmp, notice = ch[k]
    source, normalize = ch[read]
    first, check_ls, check_awk = ch[source]
    return dict(policy_shell=[k], state_scripts=[first, second],
                state_children=ch[first]+ch[second], substitutions=[read, source, cut, notice],
                other_commands=[uid, check_ls, check_awk, normalize, *ch[cut], ls, awk, cat, printf, cmp])


def cache_groups(ch, roots):
    # hdd=$(fan_cached_temp) -> disk=$(fan_disk_path) -> cat, readlink, readlink.
    paths = [ch[i][0] for i in roots]
    return dict(substitutions=roots+paths, last_readlink=[ch[k][2] for k in paths],
                keep_cat_readlink=[i for k in paths for i in ch[k][:2]])


def window(t, packed, reduced, rx=None):
    f = t.family
    h, rows = f.trace.unpack(f.physical.restore(packed))
    numbers, births, children, vec = f.tree(rows, packed['tasks']['thermal'])
    vectors = f.periodic.union(vec)
    ticks = None if rx is None else [(v['start_ns'], v['end_ns']) for v in f.events.ticks(rows)]
    active, off, wake = defaultdict(list), defaultdict(list), defaultdict(list)
    for a, b, pid in t.idle.schedule([r for r in rows if r[2] == 7]):
        if pid in numbers:
            active[numbers[pid]].append((a,b))
    for stamp, pid, group, event, args in rows:
        if group != 7:
            continue
        if event == 1 and pid in numbers:
            off[numbers[pid]].append((stamp, args[2], args[3]))
        if event == 2 and args[0] in numbers:
            wake[numbers[args[0]]].append(stamp)

    def dead(i):
        return off[i][-1][1] == t.DEAD

    def arcs(ids):
        return sorted(span for i in ids for span in active[i])

    def cost(ids):
        return dict(tasks=len(ids), open_tasks=sum(not dead(i) for i in ids), **t.sums(arcs(ids), vectors, ticks))

    def split(groups, ids):
        partition(groups, ids)
        return {key:dict(tasks=len(v), residual_ns=cost(v)['residual_ns']) for key,v in groups.items()}

    def timing(i):
        # Lifetime through last observed switch out. Never extend right-censored tasks.
        ranges = active[i]
        elapsed = ranges[-1][1]-births[i][1]
        wait = defaultdict(int)
        ready = 0
        for (_, end), (start, _), (stamp, state, preempt) in zip(ranges[:-1], ranges[1:], off[i][:-1], strict=True):
            require(end == stamp and end < start, 'switch alignment')
            woke = [n for n in wake[i] if end <= n <= start]
            if not preempt and state and len(woke) == 1:
                wait[str(state)] += woke[0]-end
                ready += start-woke[0]
            elif preempt or not state:
                ready += start-end
            else:
                wait['ambiguous'] += start-end
        first = ranges[0][0]-births[i][1]
        use = cost([i])
        require(elapsed == first+use['current_ns']+sum(wait.values())+ready, 'lifetime balance')
        return dict(ordinal=i, observed_ns=elapsed, before_first_run_ns=first,
                    runnable_ns=ready, switched_out_ns=dict(wait), **use)

    def probe_main(i):
        # The state-2 boundary is observable. A syscall identity is not.
        result = timing(i)
        cuts = [stamp for stamp, state, preempt in off[i] if state == 2 and not preempt]
        if dead(i):
            require(len(cuts) == 1, 'review probe blocking states')
            before = t.sums([(a,b) for a,b in active[i] if b<=cuts[0]], vectors, ticks)
            result['through_switch_state2_residual_ns'] = before['residual_ns']
            result['after_switch_state2_residual_ns'] = result['residual_ns']-before['residual_ns']
        return result

    def overlap(ids):
        return f.group(arcs(ids), marks, ready, irq)['rx_ready_residual_ns']

    if rx is not None:
        marks = f.periodic.edges(rx)
        tid = f.dispatch.report(h, rows, rx)['inferred_tid']
        section = [(marks[0],tid,0,0,())]+[r for r in rows if marks[0]<r[0]<marks[-1]]+[(marks[-1],tid,0,0,())]
        ready = [(b,c) for a,b,c in f.events.scheduler(section,tid)['away_wake_resume_ns'] if b < c]
        irq = f.periodic.union(vectors+ticks)

    def sampler(branch):
        k = branch['ordinal']
        lock1, lock2, sha1, sha2, policy, *power = children[k]
        ids = t.grouped(children, policy)
        partitions = dict(other=[k, lock1, lock2], policy=ids, sha256=[sha1,sha2])
        probes = []
        for i in power:
            child, = children[i]
            dog, = children[child]
            parts = [i,child,dog]
            partitions[f'probe_{len(probes)}'] = parts
            probes.append(dict(main=probe_main(i), helper=timing(child), watchdog=timing(dog),
                               branch=cost(parts)))
        groups = split(partitions, t.grouped(children,k))
        require(sum(p['residual_ns'] for p in groups.values()) == branch['residual_ns'], 'async balance')
        require(not cost(ids)['open_tasks'] and not cost([sha1, sha2])['open_tasks'], 'incomplete policy')
        result = dict(birth_ns=births[k][1], groups=groups, policy_main=timing(policy),
                      policy_parts=split(policy_groups(children,policy),ids), probes=probes)
        if rx is not None:
            result['rx_ready_residual_ns'] = {key:overlap(v) for key,v in partitions.items()}
            require(sum(result['rx_ready_residual_ns'].values()) == reduced['rx_async']['rx_ready_residual_ns'],
                    'rx overlap mismatch')
        return result

    report = dict(mask=h['mask'], samplers=[], cached_pairs=[])
    for cycle in reduced['cycles']:
        cached = []
        for b in cycle['branches']:
            if b['hypothesis']=='async':
                report['samplers'].append(sampler(b))
            if b['hypothesis']=='cached':
                cached.append(b['ordinal'])
        if cached:
            require(len(cached)==2, 'cache pair')
            ids = [i for k in cached for i in t.grouped(children,k)]
            groups = split(cache_groups(children,cached), ids)
            report['cached_pairs'].append(dict(parts=groups, **cost(ids)))
    return report


def sensitivity(windows):
    idle = [windows[f'idle{i}'] for i in range(2)]
    a, b = [v['samplers'][0]['birth_ns'] for v in idle]
    gap = b-a
    require(30_000_000_000 <= gap <= 40_000_000_000, 'unexpected period')
    pairs = [p for v in idle for p in v['cached_pairs']]
    samples = [v['samplers'][0] for v in idle]
    require(all(len(s['probes'])==2 and all(not p['main']['open_tasks'] for p in s['probes'])
                for s in samples), 'incomplete probes')
    require(all(not p['open_tasks'] for p in pairs), 'incomplete cache')
    groups = [s['groups'] for s in samples]
    scenarios = {}

    def add(key, period, ns):
        gross = sum(ns)/len(ns)
        scenarios[key] = dict(events=len(ns), mean_ns=round(gross),
                              period_ns=period, pp_at_net_pct={
                                  str(frac):round(frac*gross/period,6) for frac in [0,25,50,75,100]})

    for name in ('policy', 'sha256'):
        add(name,gap,[g[name]['residual_ns'] for g in groups])
    add('state_subtrees_only',gap,[sum(s['policy_parts'][key]['residual_ns']
                                      for key in ('state_scripts','state_children')) for s in samples])
    # Both main tasks bounded by deaths. Their watchdog tails are not.
    add('probe_mains_pair',gap,[sum(p['main']['residual_ns'] for p in s['probes']) for s in samples])
    # 5 s is a timer threshold. Include 10 s for a slower effective cadence.
    for sec in (5,10):
        add(f'cache_removed_{sec}s',sec*10**9,[p['residual_ns']-p['parts']['keep_cat_readlink']['residual_ns']
                                               for p in pairs])
    return scenarios


def run(tree):
    evidence = tree/'wiki/docs/testing/evidence'
    sys.path.insert(0,str(tree/'tools/opt-03'))
    import thermal_idle as t
    def load(name):
        raw = (evidence/name).read_bytes()
        require(sha256(raw).hexdigest()==PINS.get(name,t.PINS.get(name)), name)
        return json.loads(raw)
    thermal, fork, services = [load(p) for p in PINS]
    require(t.replay(evidence)==thermal, 'OPT-03 replay mismatch')
    idle, lcd, ge0 = [load(p) for p in INPUTS]
    traces = {f'idle{i}': (z,None) for i,z in enumerate(idle['traces'])}
    turns = {'cadence':ge0['turns']['ge0-cadence-02']}
    turns.update({name:r['transfer'] for name,r in lcd['runs'].items()})
    for name, turn in turns.items():
        for i, d in enumerate(turn['doses']):
            if d['profile']=='obs':
                traces[f'{name}{i:02}'] = (d['trace'],d['rx'])
    require(set(traces)==set(thermal['windows']), 'lost dose')
    windows = {name:window(t,packed,thermal['windows'][name],rx) for name,(packed,rx) in traces.items()
               if thermal['windows'][name]['role']=='mapped_thermal'}
    return dict(schema='opt04-s7-v1', evidence_commit=REV, pins=PINS|t.PINS, source_check=continuity(),
                windows=windows, unmapped=sorted(set(traces)-set(windows)), reference_h3=h3(services),
                sensitivity=sensitivity(windows), independent_fork_elapsed_medians_ns={
                    k:v['total_ns']['median'] for k,v in fork.items()},
                exclusions=['unknown_exec_argv_result','no_power_state_from_s7','untraced_irq_and_capture_cost',
                            'no_subtraction_from_h3','masks64_704_separate','no_addition_of_nested_groups'])


def replay():
    # Use an immutable local object, not scripts in an adjacent changing worktree.
    paths = ['tools/opt-03','tools/hr-softirq-01']+['wiki/docs/testing/evidence/'+p for p in [*INPUTS,*PINS]]
    raw = git('archive',REV,*paths)
    with tempfile.TemporaryDirectory() as tmp:
        with tarfile.open(fileobj=io.BytesIO(raw)) as archive:
            archive.extractall(tmp,filter='data')
        return run(Path(tmp))


if __name__ == '__main__':
    text = json.dumps(replay(), sort_keys=True, indent=2)+'\n'
    if sys.argv[1:] == ['--verify']:
        require(text == (HERE/'extract.json').read_text(), 'extract mismatch')
        print('OPT-04 S7 OK')
    else:
        require(not sys.argv[1:], 'use --verify or no options')
        print(text,end='')
