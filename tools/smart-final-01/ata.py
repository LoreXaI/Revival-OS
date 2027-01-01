"""Offline SAT16 accounting. Existing 1800 s rows stay immutable and separate."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
LAB = HERE.parents[1] / 'wiki/docs/testing/evidence'
P1 = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
OPT = '57502cc2a34a9f1dad0ee3502554d20d5699aa83'
PINS = {
    'ata-turn.json': '5805633b8e825706666c45e0998138b5f40f6a74e8a4c08403cff47ec9978f20',
    'ata-sat16.json': '75b39616ff2773e9c08e06755cf056b73bf2334fd9377d9f2e62bea967090f3b',
    'opt': 'db3c984683fdbb2362e620b4213094274b12fc4b21421cb96b2eb555eac51965',
    'report': 'f8c30a57fe2166bd70deb3beba084da7f4ea1a0002a230ee5d9f9f2fbc512266',
    'windows': 'dd6fd6d0258f4b15553aabd4402e1e5490a23c6898c902c953dae18f08833c71',
    'settling': '64a324fa880d67278a00d07afeb044b8f9ea7a1ff8b24068ccf8155ae4ade728',
    'qualification': '4194f49840682177f3c09efef527a5c74b3bc32e44e7fddf877b4956aff088a8',
    'unified.py': 'cd13bf7ffc94b45f49f68024f774d8246785d03326d197e9708a7b2e3c74a6dc',
}
# Synthetic SAT16 paths. Order and bytes checked across both ARM binaries.
POLLS = ('E5', 'EC', 'D0', 'D1', 'DA')
LOG = ('E5', 'EC', 'D0', 'D5:06')
PATHS = dict(power=('E5',), admit=POLLS, before=LOG, start=('E5','EC','D0','D4:02'),
             running=POLLS, full=POLLS+('D5:01','D5:06'), terminal=POLLS, after=LOG,
             standard=LOG, standby=('E5',))
CASES = {'steady': ((),0), 'skip1': ((600,),0), 'skip2': ((600,900),0),
         'skip3': ((600,900,1200),0), 'stop1': ((),1), 'stop2': ((),2),
         'stop3': ((),3), 'stop14': ((),14), 'both3': ((600,900,1200),3),
         'both14': ((600,900,1200),14)}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def checked(name, blob):
    check(sha256(blob).hexdigest() == PINS[name], name)
    return blob


def command(h):
    check(re.fullmatch('[0-9a-f]{32}', h) and h.startswith('85'), 'SAT16')
    b = bytes.fromhex(h)
    if b[14] in (0xe5, 0xec):
        return h[28:30].upper()
    check(b[14] == 0xb0 and b[10] == 0x4f and b[12] == 0xc2, 'SMART')
    return h[8:10].upper() + (':'+h[16:18] if b[4] in (0xd4, 0xd5) else '')


def console_data(directory):
    console = (directory/'console').read_bytes()
    meta = (directory/'start.json').read_bytes()
    end = json.loads((directory/'end.json').read_bytes())
    check(sha256(console).hexdigest() == end['console'] and
          sha256(meta).hexdigest() == end['start.json'], 'guest receipt')
    lines = console.splitlines()
    check(lines.count(b'FINISH rc=0') == 1, 'incomplete guest')
    return lines, json.loads(meta), end


def receipt(directory):
    lines, meta, end = console_data(directory)
    check(lines.count(b'PASS ATA SAT16 guard, start, poll, terminal and logs') == 1, 'ATA guest')
    raw = [line.decode('ascii') for line in lines if line.startswith(b'ATA ')]
    kit = meta['kit']
    return dict(console_sha256=end['console'], start_sha256=end['start.json'], rows=raw,
                assets={key:kit[key] for key in ('ata-guest.sh','ata-reply.so','builtin','trial')})


def guest(rows):
    by_name = {}
    for line in rows:
        tag, name, variant, rc, *trace = line.split()
        check(tag=='ATA', 'tag')
        check(name in PATHS and variant in ('builtin','trial') and
              rc == ('90' if name == 'standby' else '0'), 'guest case')
        check(tuple(map(command,trace)) == PATHS[name], name)
        pair = by_name.setdefault(name,{})
        check(variant not in pair, 'duplicate guest result')
        pair[variant] = trace
    check(by_name.keys() == PATHS.keys() and
          all(len(pair)==2 and pair['builtin']==pair['trial'] for pair in by_name.values()),
          'guest parity')


def h3(physical):
    check(physical['p1']==P1, 'stock p1')
    windows = physical['running']
    def sum_dict(rows):
        return {key:sum(row[key] for row in rows) for key in rows[0]}
    return dict(p1=P1, running=dict(windows=len(windows),
                counters=[sum_dict([w['counts'][r] for w in windows]) for r in (0,1)],
                ticks=sum_dict([w['ticks'] for w in windows])),
                transition=dict(counters=physical['boundary_counts'], ticks=physical['boundary_ticks']),
                tick_hz=100, cdb=None, d0=None)


def sources():
    def read(name):
        folder = 'smart-final-01/v1' if name == 'qualification' else 'smart-01/unified-v1'
        return json.loads(checked(name, (LAB/folder/(name+'.json')).read_bytes()))
    opt = json.loads(checked('opt', subprocess.check_output(
        ['git','show',OPT+':wiki/docs/testing/evidence/opt-04/v1/smart.json'],cwd=HERE)))
    check(opt['p1']==P1, 'source p1')
    for test, path in [('scheduler',POLLS),('health',PATHS['full'])]:
        for power, seq in opt['traces'][test].items():
            check(tuple(command(row.split()[0]) for row in seq) ==
                  (path if power=='255' else PATHS['standby']), 'old CDB')
    for label in ('baseline','final'):
        obs = read('report')[label]['observations']
        for proof in ('TRACE original 5 1','TRACE share 5 1','TRACE full 7 1','TRACE protected 1 0'):
            check(proof in obs, 'SMART01')
    boot = read('qualification')['guest']['2']['rows']
    for case, rc, cdb, d0 in [('power',0,1,0),('hit',0,7,1),('checksum',4,3,1),('stop-0',90,1,0)]:
        for mode in ('builtin','trial'):
            check(any(x.startswith(f'PROFILE {case} {mode} {rc} {cdb} {d0} ') for x in boot), case)
    f = HERE.parent/'smart-01/unified.py'
    old = {'__name__':'historical'}
    exec(compile(checked('unified.py',f.read_bytes()),str(f),'exec'),old)
    windows = read('windows')
    return old['simulate'], windows, h3(read('settling'))


def budget(**invocations):
    check(all(k in PATHS and type(n) is int and n>=0 for k,n in invocations.items()), 'command')
    return {key:sum(n * (len(PATHS[k]) if key=='cdb' else PATHS[k].count('D0'))
                    for k,n in invocations.items()) for key in ('cdb','d0')}


# One admitted role in a two-member RAID1. Quiet sample and admission both
# probe both members. No other candidates, deferral retries or PM changes.
STAGES = dict(settling=budget(power=2,admit=2), admission=budget(power=2,admit=2),
              start=budget(before=1,admit=1,start=1), terminal=budget(terminal=1,after=1))


def turn_budget(stage, rows):
    """Match the contracted sequence, including member order, before weighting."""
    check(stage in ('start','lost'), 'turn stage')
    target = 'b' if stage=='start' else 'c'
    prepare = '-H -c'
    share = '-H -c -A -b exit'
    logs = '-b exit -l xselftest,selftest'
    plan = [('power', '', 'b'), ('power', '', 'c'),
            ('admit',prepare,'b'), ('admit',prepare,'c')] * 2
    plan += [('before',logs,target), ('admit',prepare,target), ('start','-t long',target)]
    if stage=='lost':
        plan += [('running',share,target)]
    plan += [('terminal',prepare if stage=='start' else share,target), ('after',logs,target)]
    expected = [f'{opts} /run/smart-final-turn/dev/sd{role}'.lstrip() for _,opts,role in plan]
    check(rows==expected, 'wrong turn sequence')
    paths = [op for op,_,_ in plan]
    cost = budget(**{name:paths.count(name) for name in set(paths)})
    return dict(calls=len(paths), role='rd0' if target=='b' else 'rd1', synthetic_weight=cost)


def migration(directory):
    report = json.loads((directory/'report.json').read_bytes())
    stages = ('start','cut','protect','resume','lost','return')
    check(set(report)==set(stages) and len({r['boot'] for r in report.values()})==6,
          'six distinct boots')
    check(report['start']['p1']==report['return']['p1']==P1 and
          report['cut']['p1']==report['resume']['p1']==report['lost']['p1'], 'p1')
    result = {}
    for stage in stages:
        lines, meta, end = console_data(directory/stage/'run')
        check(lines.count(f'MIGRATION {stage} PASS'.encode())==1,'migration')
        record = report[stage]
        check(record['console']==end['console'] and
              record['starts']==(['sdb','sdc'] if stage in ('lost','return') else ['sdb']),
              'starts')
        rows = [line.decode('ascii').removeprefix('TURN-PROBE ') for line in lines
                if line.startswith(b'TURN-PROBE ')]
        if stage in ('start','lost'):
            cost = turn_budget(stage,rows)
        else:
            check(not rows,'unexpected scheduler probes')
            cost = dict(calls=0,role=None,synthetic_weight=budget())
        result[stage] = dict(console_sha256=end['console'],start_sha256=end['start.json'],
                             p1_sha256=record['p1'],fixture=meta['kit']['turn.sh'],probes=rows,**cost)
    return result


def span(rows):
    return {k:[min(r[k] for r in rows),max(r[k] for r in rows)] for k in rows[0]}


def member(simulate, kind, step, phase, case):
    """Scheduler first on ties. [1,finish) contains only running observations.
    A valid prior observation is never itself a terminal certificate.
    """
    lost, gap = CASES[case]
    finish = 1800
    check(kind in ('REF','AB','C') and step in (30,32,33) and 0<=phase<step, 'geometry')
    pre = simulate(kind,step,phase,lost,gap,horizon=finish-1)
    nominal = simulate(kind,step,phase,lost,gap,horizon=finish)
    reuse_at_edge = nominal['reused']-pre['reused']
    # Postulate a final-decile 240/241 or expired offer at the edge,
    # obliging the scheduler to issue a fresh terminal query.
    check(pre['polls']+pre['reused']+len(lost)==finish//300-1, 'poll balance')
    cmd = budget(power=pre['passive'],running=pre['polls'],full=pre['renewed'])
    check(cmd==dict(cdb=pre['total'],d0=pre['d0']), 'phase budget')
    total = {k:v+sum(s[k] for s in STAGES.values()) for k,v in cmd.items()}
    # Counterfactual finish just after an eligible 242..249 offer: one more
    # period until a fresh terminal query. The full stamp is <=120 s old,
    # hence exactly one full renewal before +300 (210..242 s cadence).
    # All losses described in CASES are over by 1800.
    extra_pairs = sum((t-phase)%step==0 for t in range(finish, finish+300))
    extra = budget(power=2*extra_pairs, full=1) if reuse_at_edge else budget()
    return dict(**total, running_polls=pre['polls'], reuses=pre['reused'],
                eligible_edge_cdb=total['cdb']+extra['cdb'], eligible_edge_d0=total['d0']+extra['d0'],
                eligible_edge_finish_s=finish+300*reuse_at_edge,
                passive_each=pre['passive']//2, full=pre['renewed'],
                peer_d0=2, active_d0=total['d0']-2,
                peer_cdb=12+pre['passive']//2, active_cdb=total['cdb']-12-pre['passive']//2,
                publication_expired_s=pre['publication_expired_s'],
                thermal_expired_s=pre['thermal_expired_s'], max_age_s=pre['oldest_s'],
                would_defer_if_still_eligible=reuse_at_edge)


def replay(directory=None, migration_root=None):
    simulate, archived, physical = sources()
    arm = json.loads(checked('ata-sat16.json', (HERE/'ata-sat16.json').read_bytes()))
    guest(arm['rows'])
    check(sha256((HERE/'ata-guest.sh').read_bytes()).hexdigest()==arm['assets']['ata-guest.sh'],
          'fixture differs from guest')
    if directory:
        check(receipt(directory)==arm, 'guest differs from pinned receipt')
    turns = json.loads(checked('ata-turn.json', (HERE/'ata-turn.json').read_bytes()))
    for stage, record in turns.items():
        if stage in ('start','lost'):
            cost = turn_budget(stage,record['probes'])
            check(all(record[k]==v for k,v in cost.items()), 'wrong weighting')
        else:
            check(not record['probes'] and record['calls']==0,'unexpected scheduler calls')
    if migration_root:
        check(migration(migration_root)==turns, 'migration differs from pinned receipts')
    table = {}
    for step in (30,32,33):
        for case,(lost,gap) in CASES.items():
            for kind in ('REF','AB','C'):
                key = f'{step}-{case}-' + ('C120' if kind=='C' else kind)
                if key in archived:
                    check(span([simulate(kind,step,p,lost,gap) for p in range(step)])==archived[key],key)
                phases = [member(simulate,kind,step,p,case) for p in range(step)]
                row = span(phases)
                row['edge_defer_phases'] = sum(r['would_defer_if_still_eligible'] for r in phases)
                del row['would_defer_if_still_eligible']
                table[key] = row
    return dict(schema='smart-final-ata-1',pins=PINS, guest=arm, physical_h3=physical,
                boundary_basis='guest-synthetic', migration=turns,
                fixed=STAGES, paths=PATHS, one_role=table,
                limits=['SAT16 modeled from successful fixture without General Purpose Logging, no real ATA trace',
                        'per admitted role, two clean admissions, [1,1800) running, poll first',
                        'full sample at zero already valid, no additional cron, no wake or host I/O',
                        'terminal at 1800 assumes non-reusable final sample and conclusive log',
                        'edge_defer_phases instead assume a recent eligible running sample',
                        'Health counts only during running, not in preceding quiet qualification',
                        '75s expiration in a synthetic publisher model, not the measured fan',
                        'no bound on unobserved wake, GP log, retry, timeout or lost receipt'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--guest',type=Path,help='directory containing console and both guest receipts')
    parser.add_argument('--migration',type=Path,help='six boot directories and report.json')
    args = parser.parse_args()
    print(json.dumps(replay(args.guest,args.migration),indent=2,sort_keys=True))
