# SPDX-License-Identifier: GPL-3.0-or-later
"""READ-04B. Orthogonal delivery, first use and withdrawal sensitivities."""
from hashlib import sha256
import json
from pathlib import Path
from subprocess import check_output
from .front import grants, service, M, MS, Q, START, END
from .native_matrix import Sequential
from .first import require

R03 = '6b7ffb755453a87fcba8f433d2cdf6e2d044fb03'
PIN = 'c3d117af876f4120c9f2c4387b54bca047eefa9f881fde72e6eaa0683c8fd633'
FIELDS = 'MiB_s first_ms rest_p99_MiB_ms rest_max_MiB_ms data_both_ms unused_KiB jumps commands'.split()


def allocator():
    path = 'wiki/docs/testing/evidence/raid1-read-03/opportunity-v1/contrast.json'
    raw = check_output(['git','show',R03+':'+path],cwd=Path(__file__).parent)
    require(sha256(raw).hexdigest()==PIN,'READ03C')
    comp = json.loads(raw)
    return dict(sha256=PIN, source=path, commit=R03, units=comp['units'],
                guarded=[r['delta']['9'] for r in comp['blocks']])


def trial(lead, group=0, **kw):
    pick = Sequential('wide',group) if group else None
    return service('one',lead=lead,pick=pick,**kw)


def same(a,b):
    require(sum(a['sectors'])==sum(b['sectors']) and
            a['unused_KiB']==b['unused_KiB'] and a['max_ahead_KiB']==b['max_ahead_KiB'],'budget')


def transport():
    # Probe transport capacity separately from storage. Equal total byte budget
    # is also compared by transferring a fixed 384 KiB between the two queues.
    rows = {}
    for cap in (76.5,110,220):
        for unit in (128,256,512):
            for x in range(0,513,Q):
                for lead,q in {(x,0),(0,x),(x,max(0,384-x))}:
                    r = trial(lead,cap=cap,unit=unit,queue_kib=q)
                    rows[f'{cap}-{unit}-{lead}-{q}'] = [r[k] for k in FIELDS]
    # v2 steady state, one 512 KiB BIO. 384 KiB delivered before next marker.
    period = 5.05 + 375/110
    return dict(steady_110_ms=period, steady_MiB_s=500/period, rows=rows)


def crossover():
    # Same application dose before and after each change. No tuning on hardware.
    results = {}
    for seek in (2,10,20):
        for group in (1024,2048,4096):
            row = []
            for lead in range(0,4097,128):
                a = trial(lead,seek=seek)
                b = trial(lead,group,seek=seek)
                same(a,b)
                row.append([lead,a['MiB_s'],b['MiB_s'],b['data_both_ms'],b['rest_p99_MiB_ms'],
                            b['unused_KiB'],b['positioning_hidden_ms']])
            results[f'{seek}-{group}'] = dict(grid=row,first_gain_KiB=next(
                (l for l,x,y,*_ in row if y>x),None),first_5pct_KiB=next(
                (l for l,x,y,*_ in row if y>=1.05*x),None))
    return results


def mechanical():
    # First command cost is startup+delay1. Do not equate any delay to standby.
    cases = {}
    for lead in (2048,4096):
        for peer,cap in ((100,0),(100,110),(75,0),(40,0),(40,153)):
            kw = dict(lead=lead,cap=cap,peer=peer)
            a = trial(**kw)
            for delay in (0,400,4000):
                b = trial(**kw,group=lead,delay1=delay)
                same(a,b)
                cases[f'{lead}-{peer}-{cap}-{delay}'] = dict(one=a['MiB_s'],pair=b)
    # A finite set of stop points. A crossover at a point need not persist.
    grid = (17,20,24,32,48,64,80,96,112,128,144,160,192,224,264,384,512,1024,1536)
    points = {}
    for cap in (0,110):
        for delay in (0,400,4000):
            rows = []
            for n in grid:
                a = trial(4096,cap=cap,stop=n*M)
                b = trial(4096,4096,cap=cap,stop=n*M,delay1=delay)
                same(a,b)
                rows.append([n,round(a['total_ms']-b['total_ms'],4),b['unused_KiB']])
            points[f'{cap}-{delay}'] = rows
    idle = {}
    for gap_ms in (25,100,1000):
        for competitor in (0,1):
            for group in (0,4096):
                idle[f'{gap_ms}-{competitor}-{group}'] = trial(4096,group,competitor=competitor,
                                                               idle_cost=(gap_ms,400))
    return dict(cases=cases, stop_grid=points, idle=idle)


def calendar(lead, cut, gradual):
    # Strict revocation keeps everything issued before cut. Gradual release
    # spends only residual credit: after the cut advance by >=1024 per 512
    # until back to native. No skipped position, never grow the issued horizon.
    issued = 0
    prev = 0
    for marker,off,size in grants(lead,4096,0,False,END):
        if marker>=cut:
            if not issued:
                issued = off
                prev = cut
            base = off-128
            marker = min(base,prev+1024) if gradual else base
            prev = marker
        if marker<END:
            yield marker,off,size


def withdraw(lead, cut, mode, rate, peer, gradual=False, delay1=0):
    # The anchor modes are ideal controls. They cannot compel MD to issue
    # against a preferred disk on an unsafe array. Anchor = primer owner.
    schedule = list(calendar(lead,cut,gradual))
    seq = Sequential('wide',lead)
    owner = returned = None
    post = 0
    assigned = [0,0]

    def choose(pos, marker, t, first, second, other):
        nonlocal owner,returned,post
        if marker<cut:
            disk = seq(pos,marker,t,first,second,other)
            assigned[disk] += 512
            return disk
        if owner is None:
            owner = seq.seq
        post += 1
        if mode=='stay':
            return owner
        if mode=='keep':
            return seq(pos,marker,t,first,second,other)
        if returned is None and (mode=='anchor' or not first and not second):
            returned = pos
        if returned is None:
            return owner
        if mode=='dominant':
            # Idealised view of the volume. Counts exclude the primer, and
            # are assigned bytes, not measured head speed or completed I/O.
            return owner if assigned[0]==assigned[1] else int(assigned[1]>assigned[0])
        return 0

    r = service('one',lead=lead,rate=rate,peer=peer,schedule=schedule,pick=choose,delay1=delay1)
    return dict(precut_KiB=assigned,owner=owner,returned=returned,post=post,**r)


def warmup():
    # Does the member given more work necessarily offer faster subsequent
    # service? Exclude the primer and charge only the very first use of rd1.
    rows = {}
    for rate,peer in ((100,40),(40,100)):
        for cut in (17,24,32,48,96):
            for delay in (0,400):
                for mode in ('stay','anchor','dominant'):
                    key = f'{rate}-{peer}-{cut}-{delay}-{mode}'
                    rows[key] = withdraw(4096,cut*M,mode,rate,peer,delay1=delay)
    return rows


def exits():
    cases = {}
    for rate,peer in ((100,40),(40,100),(100,100)):
        for lead in (2048,4096):
            for cut in (96*M,96*M+512,99*M,100*M):
                runs = {}
                for gradual in (0,1):
                    for mode in ('stay','keep','anchor','drain','dominant'):
                        r = withdraw(lead,cut,mode,rate,peer,gradual)
                        if runs:
                            same(next(iter(runs.values())),r)
                        runs[f'{mode}-{gradual}'] = r
                cases[f'{rate}-{peer}-{lead}-{cut}'] = runs
    return cases


def rearm(lead, prefix):
    # Synthetic failed window, not a Linux VM trace. A missing marker after
    # a resident or partial grant can cause a sync miss. Use a fresh primer
    # as a conservative recovery scenario, including its initial short BIOs.
    base = START + 80*M
    for marker,off,size in grants(lead,4096,0,False,END):
        if off == base:
            if prefix:
                yield marker,off,prefix
            break
        yield marker,off,size
    cursor = base + prefix
    for marker,off,size in grants(0,4096,0,False,END-cursor):
        yield cursor+marker,cursor+off,size


def disruption():
    cases = {}
    for lead,q in ((0,0),(0,384),(384,0),(4096,0)):
        kw = dict(lead=lead,cap=110,queue_kib=q)
        outcomes = dict(intact=trial(**kw),withdraw=trial(**kw,pressure_at=96*M))
        for prefix in (0,128,256,384,512):
            outcomes[f'prefix{prefix}'] = trial(**kw,schedule=rearm(lead,prefix))
        for unit in (128,256,512):
            # One disk to isolate the seek from changes in the MD decision.
            outcomes[f'gap{unit}'] = trial(**kw,unit=unit,gap=3072)
        cases[f'{lead}-{q}'] = outcomes
    return cases


def suite():
    return dict(fields=FIELDS,read03c=allocator(),transport=transport(),cross=crossover(),
                mechanical=mechanical(),exits=exits(),warmup=warmup(),disruption=disruption())


if __name__ == '__main__':
    if not __debug__:
        raise SystemExit('checks required')
    print(json.dumps(suite(),sort_keys=True,indent=1))
