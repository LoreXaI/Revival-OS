# SPDX-License-Identifier: GPL-3.0-or-later
"""Read geometry, possible MD schedules and conditional budgets, never clock alignment."""
from math import ceil
from statistics import median

from ..first import M, require
from ..selector import Pair
from ..startup import history, peaks, LONG_NS
from .capture import DISK, LOCAL, RAM, diff, source


def geometry(r, ns):
    ms = ns / 1e6
    kib = r['server_B'] / 1024 / r['ops']
    depth = r['response_ms'] / ms
    return dict(mean_KiB=kib, mean_ms=r['response_ms']/r['ops'], response_depth=depth,
                execution_depth=r['execute_ms']/ms, pending_proxy_KiB=kib*depth,
                at_send_all_rpc=r['req_u']/r['sends'])


def delivery(steps):
    require(min(steps)>0,'non-monotone')
    def rate(seq):
        return len(seq)*1e9/sum(seq) if seq else None
    peak = steps.index(max(steps))
    med = median(steps)
    # Sensitivity only. No causal inference or extrapolation to a faster drive.
    return dict(total_MiB_s=rate(steps), first_ms=steps[0]/1e6, rest_MiB_s=rate(steps[1:]),
                max_at=peak+1, max_ms=steps[peak]/1e6, peaks=peaks(steps),
                prior16=rate(steps[max(0,peak-16):peak]), next16=rate(steps[peak+1:peak+17]),
                prior_no_first=rate(steps[1:peak]), after=rate(steps[peak+1:]),
                replace_max=rate(steps[:peak]+[med]+steps[peak+1:]),
                replace_all_long=rate([med if v>=LONG_NS else v for v in steps]),
                windows=[dict(at=i+1, start=max(0,i-4)+1,
                              ms=[v/1e6 for v in steps[max(0,i-4):i+5]])
                         for i,v in enumerate(steps) if v>=LONG_NS or i==peak])


def schedules(members):
    """Illustrative 64/128/512 KiB BIOs. Merge contiguous pairs within runs.
    Synthetic jumps, initial head and one pending predecessor are free variables.
    """
    sequences, bounds = [], []
    for rd in ['rd0','rd1']:
        reads, merges, sectors = members[rd][:3]
        n = reads + merges
        require(sectors%128==0 and n, rd)
        units = sectors//128
        wide = max(0,ceil((units-2*n)/6))
        small = 2*n + 6*wide - units
        mid = n-small-wide
        require(mid >= 2*merges and min(small,wide)>=0, 'size mix')
        sequences.append([256]*mid + [128]*small + [1024]*wide)
        bounds.append(dict(min_gt128_if_max512=wide, total_MiB=sectors/2048,
                           n64=small, n128=mid, n512=wide))
    examples = []
    for order in ((0,1),(1,0),(0,1,0),(1,0,1)):
        md = Pair()
        md.reset(0)
        pos = 1<<21
        md.next[order[0]] = pos
        pending = None
        issued = [0,0]
        sizes = [0,0]
        breaks = []
        for i,d in enumerate(order):
            if i:
                breaks.append(sum(sizes)/2048)
                pos += 6144
            n = len(sequences[d])//2 if d in order[i+1:] else len(sequences[d])
            for sec in sequences[d][issued[d]:n]:
                require(md.issue(pos,sec,0)==d,'native choice')
                if pending:
                    md.done(*pending)
                pos += sec
                issued[d] += 1
                sizes[d] += sec
                pending = d,pos
        md.done(*pending)
        for d in (0,1):
            reads, merges, sectors = members['rd'+str(d)][:3]
            require((issued[d]-merges,sizes[d])==(reads,sectors),'counter conservation')
        examples.append(dict(order=order, cuts_MiB=breaks))
    extra = sum(sizes)/2048-264
    return dict(bins=bounds, examples=examples,
                first_bin_if_one_switch=[[ceil(x['total_MiB']-extra),ceil(x['total_MiB'])] for x in bounds])


def budget(rate, t, local=100):
    disk = 264/local
    wire = 264/rate
    return dict(serial_s=disk+wire, ideal_s=max(disk,wire),
                overlap_minus_other_s=disk+wire-t,
                limit_response_ms_at_1_94_for_100={'128':1.94*125/local,'256':1.94*250/local})


def validation(series):
    result = {}
    for key,p in series['rows'].items():
        t = p['delivery_ns']
        c = p['client']
        require(len(t)==264 and c['normal_B']==c['server_B']==264*M, 'new series')
        result[key] = dict(delivery=delivery(diff([0]+t[:-1],t)), rpc=geometry(c,p['span_ns']),
                           after16_MiB_s=248e9/(t[-1]-t[15]),
                           dispatch_extra_KiB=c['pages']*4-264*1024,
                           reader_MiB_s=264e9/p['span_ns'])
    return result


def analyse(phy, guests, series):
    runs = {}
    for r in source(RAM+'results.json'):
        if r['profile_kib']==256:
            x = r['read']
            runs['ram-'+str(r['arm'])] = (x['timing']['delivery_ns'], x['transfer']['rpc']['READ'])
    disk = {}
    for r in source(DISK+'nfs.json'):
        if r.get('verified'):
            runs[r['test']] = (r['delivery_ns'],r['read'])
            disk[r['test']] = r
    require(runs.keys()==phy.keys(), 'coverage')
    out = {}
    for k,(t,stats) in runs.items():
        p = phy[k]
        c = p['client']
        require(c['ops']==stats['operations'] and all(c[a]==stats[a] for a in
                ('response_ms','queue_ms','execute_ms')), 'published RPC')
        steps = diff([0]+t[:-1],t)
        row = dict(delivery=delivery(steps), rpc=geometry(c,t[-1]))
        out[k] = row
        if k not in disk:
            require(c['ops']==128 and c['server_B']==32*M, k)
            continue
        r = disk[k]
        s = p['server']
        n = c['ops']
        require(len(t)==264 and c['server_B']==n*131072==r['client_B'] and
                c['sends']==c['receives']+1 and c['readpages']==r['server_reads']==n+1 and
                c['pages']==32*(n+1) and r['server_B']==[(n+1)*131072,0], k)
        prev = p['prior_tail']
        if prev:
            require(prev['ops']==1 and prev['server_B']==131072 and not prev['normal_B'], 'tail')
        require(s['md0'][0]==sum(sum(s[a][:2]) for a in ('rd0','rd1')), 'MD vs members')
        row.update(mode=r['mode'], md_reads=s['md0'][0], md_busy_ms=s['md0'][9],
                   member_busy_ms=[s[a][9] for a in ('rd0','rd1')],
                   member_read_ms=[s[a][3] for a in ('rd0','rd1')],
                   frame_ms=s['uptime'][0]*10, irq=r['irq'],
                   frame_cpu_ms=10*sum(s['cpu'][i] for i in [0,1,2,5,6,7]),
                   budget=budget(out['ram-2']['delivery']['total_MiB_s'],t[-1]/1e9))
        if r['mode']=='single':
            row['hypotheses']=schedules(r['members'])
    old = {}
    for kind,g in history().items():
        for i,r in enumerate(g['rows']):
            n = r['nfs']
            v = n['rpc']['READ']
            elapsed = sum(r['step_ns'])
            old[f'{kind}-{i+1}'] = dict(md_KiB=r['md_KiB'],delivery=delivery(r['step_ns']),
                ops=v['operations'], mean_KiB=n['bytes']['server_read']/1024/v['operations'],
                response_depth=v['response_ms']*1e6/elapsed)
    local = source(LOCAL)
    for i,(md,r) in enumerate(zip(local['order'],local['rows'],strict=True)):
        old[f'local-{i+1}']=dict(md_KiB=md,delivery=delivery(r['reader']['step_ns']))
    for r in source(DISK+'local.json'):
        if r['test'].startswith('long'):
            old[r['test']]=dict(md_KiB=128,delivery=delivery(r['step_ns']))
    guest = {k:[geometry(r,r['time_ns']) for r in g['rows']] for k,g in guests.items()}
    return dict(physical=out, reference=old, guest=guest, validation=validation(series))
