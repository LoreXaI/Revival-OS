#!/usr/bin/env python3
"""Read only the sealed excluded REF session. Never produce an admission."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
import observer

sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'raid1-opt-01'))
from custody import verify, timeline, idle
from mixed import need, MIB, ZERO, stats, pair

PARENT = "31ac371118a6face83f57564a7178e513d63d00d5461c40e5211c6e6ab4c2024"
CHILD = "6089d01cf15a26dfb1c3ce9cde52576d8fe5236d65a85001c321e7656228f6a9"
STAT = ('reads merged_reads read_sectors read_ms writes merged_writes write_sectors '
        'write_ms in_flight io_ms weighted_io_ms discards merged_discards discard_sectors '
        'discard_ms flushes flush_ms').split()


def read(path):
    return json.loads(path.read_bytes())


def trace(rows):
    need([x['event'] for x in rows] == ['begin']+['eligible','submit','recv','sink']*49+['end'],
         'incomplete event chain')
    rows = [{k: int(v) for k,v in x.items() if k != 'event'} for x in rows]
    begin = rows[0]['start_ns']
    last = first = begin
    sinks, latency, send, copies, between, credits = [], [], [], [], [], []
    for row in rows:
        need(last <= row['start_ns'] <= row['end_ns'] and not row['status'], 'order/status')
        last = row['end_ns']
    need(rows[-1]['file_bytes'] == rows[-1]['result'] == rows[0]['length'] == 49*MIB, 'size')
    for i in range(49):
        e,s,r,w = rows[1+4*i:5+4*i]
        need(all(x['max_read'] == MIB and x['cipher_id'] == 1 for x in (e,s,r)), 'profile')
        need(s['seq'] == r['seq'] == i+1 and all(x['length'] == MIB and
             x['offset'] == i*MIB for x in (s,r,w)), 'READ order')
        need(r['result'] == w['result'] == MIB and w['file_bytes'] == (i+1)*MIB, 'short')
        credits.append(s['credit_pre'])
        between.append(s['start_ns']-first)
        send.append(s['end_ns']-s['start_ns'])
        latency.append(r['end_ns']-s['end_ns'])
        copies.append(w['end_ns']-r['end_ns'])
        first = w['end_ns']
        sinks.append(first-begin)
    gaps = [b-a for a,b in zip(sinks,sinks[1:])]
    elapsed = last-begin
    need(sum(map(sum, (between,send,latency,copies))) == sinks[-1], 'wall decomposition')
    phases = dict(before_submit=between, submit=send, submitted_to_recv=latency,
                  recv_to_sink=copies, internal=gaps)
    return dict(elapsed_ns=elapsed, bytes=49*MIB, rate_MiB_s=49e9/elapsed,
                first_recv_ns=rows[3]['end_ns']-begin, first_sink_ns=sinks[0], delivered_ns=sinks,
                min_credit_pre=min(credits), max_outstanding=1, cipher_id=1,
                phases={k:dict(**stats(v),total_ns=sum(v)) for k,v in phases.items()},
                max_read_number=2+gaps.index(max(gaps)),
                gt_ms={str(t):sum(x>t*10**6 for x in gaps) for t in (16,100,150,200,250,500)},
                p99_ms=None, per_read_ns={k:v for k,v in phases.items() if k!='internal'}), begin, last


def counters(a, b):
    seconds = (b['cs'][0]+b['cs'][1]-a['cs'][0]-a['cs'][1])/200
    need(seconds > 0 and a['cs'][1] < b['cs'][0], 'bounds')
    out = {}
    for key in a['stats'].keys() & b['stats'].keys():
        x,y = a['stats'][key], b['stats'][key]
        d = {k:y[k]-x[k] for k in STAT if k != 'in_flight'}
        need(min(d.values()) >= 0, 'counter reversal')
        out[key] = dict(delta=d, inflight=[x['in_flight'],y['in_flight']],
            mean_read_KiB=d['read_sectors']/2/d['reads'] if d['reads'] else None,
            read_MiB_s=d['read_sectors']/2048/seconds, mean_depth=d['weighted_io_ms']/1000/seconds)
    return dict(from_cs=a['cs'], to_cs=b['cs'], seconds_midpoint=seconds, devices=out)


def frame(f):
    stats = {'md':dict(zip(STAT, f['array_stat'],strict=True))}
    for i,m in enumerate(f['members']):
        stats['whole'+str(i)] = dict(zip(STAT,m['stat'],strict=True))
    return dict(cs=[round(f[k]*100) for k in ('uptime','uptime_end')], stats=stats)


def system(a, b):
    """Report only deltas across explicitly bounded frames, not a GET rate."""
    def delta(k):
        return {key:b[k][key]-v for key,v in a[k].items() if v is not None and b[k][key] is not None}
    def diff(key):
        return [y-x for x,y in zip(a[key], b[key], strict=True)]
    cpu = diff('cpu')[:8]
    netdev = diff('eth0_net_dev')
    need(min(cpu+netdev) >= 0, 'counter reversal')
    return dict(from_s=a['uptime'], to_s=b['uptime'], cpu_ticks=cpu,
                global_busy_ms=10*(sum(cpu)-cpu[3]-cpu[4]),
                irq=delta('irq'), softirq=delta('softirq'),
                eth0_rx_B=netdev[0], eth0_tx_B=netdev[8], eth0_delta=netdev,
                available_KiB=[f['mem_available_kib'] for f in (a,b)],
                soc_C=[f['soc_c'] for f in (a,b)])


def inspect(root, payload=None):
    child = root/(root.name+'-smb')
    counts = [verify(root,PARENT),verify(child,CHILD)]
    status = read(root/'result.json')
    need(not status['timing_eligible'] and not status['functional_eligible'], 'excluded only')
    ctrl = read(root/'controller.json')
    need(ctrl['final']=='cancelled_verified' and not ctrl['valid'], 'cancel')
    pc = {k:int(ns) for ns,k,*_ in [s.split() for s in (root/'events.pc').read_text().splitlines()]}
    raw = child/'get-prefix.csv'
    with raw.open(newline='') as fh:
        transfer, start, end = trace(list(csv.DictReader(fh)))
    need(pc['READY'] < start < end < pc['STOP'], 'owner envelope')
    transfer['sha256_trace'] = sha256(raw.read_bytes()).hexdigest()
    if payload is not None:
        need(payload.is_file() and not payload.is_symlink() and payload.stat().st_size==49*MIB, 'copy')
        need(sha256(payload.read_bytes()).hexdigest()==ZERO, 'payload digest')
        proof = read(payload.with_name('payload-proof.json'))
        retained, = read(child/'retained.json')
        need(proof['parent_manifest_sha256']==PARENT and proof['child_manifest_sha256']==CHILD and
             proof['expected_sha256']==proof['sha256']==proof['archive_readback']['sha256']==ZERO
             and proof['bytes']==proof['copied_source']['bytes']==retained['size']==49*MIB and
             all(proof['copied_source'][k]==retained[k] for k in ('dev','ino')), 'FD chain')
        transfer['payload_sha256'] = ZERO
        transfer['proof_sha256'] = sha256(payload.with_name('payload-proof.json').read_bytes()).hexdigest()
    fault = read(child/'client-proxy-faults.json')['client']
    veto = read(child/'after-active96-veto.json')
    budget = read(child/'application-budget.json')
    need(end < fault['monotonic_ns'] < veto['begin_ns'] < pc['STOP'], 'distinct failures')
    pre = idle(root,'before') + idle(root,'after')
    edges = []
    for side in ('before','client-before'):
        record = read(child/(side+'-active96.json'))
        blob = (child/(side+'-active96.jsonl')).read_bytes()
        f = record['frame']
        need(sha256(blob).hexdigest()==record['raw_sha256'] and f==json.loads(blob) and
             f['guard_verified'] and f['coherent'] and f['sync_action']=='check' and
             record['end_ns'] < start, 'pre GET')
        edges.append(f)
    storage = [read(child/(name+'-edge.json'))['storage_detail'] for name in ('before','after')]
    for f in pre+edges:
        need(all(s['role_diskseq']==[m['diskseq'] for m in f['members']] and
             s['array_diskseq']==f['array_diskseq'] for s in storage) and
             f['boot_sha256']==pre[0]['boot_sha256'], 'device identity')
    bounds = [dict(cs=s['stat_cs'],stats=s['stat']) for s in storage]
    def reduced(f):
        return dict(members=[m['stat'] for m in f['members']],
                    **{k:f[k] for k in ('uptime','uptime_end','done_kib','cpu','irq','array_stat')})
    rpc, = read(child/'edge-rpc.json')
    need(rpc['side']=='before' and rpc['begin_ns'] < rpc['pc_ns'] < start, 'PRE')
    need([(x['file'],x['line']) for x in fault['frames'][-2:]]==
         [('wire.py',30),('wire.py',12)], 'timeout location')
    observers = observer.observe(child,start,end)
    retained, = read(child/'retained.json')
    windows = {'PRE':(rpc['begin_ns'],rpc['pc_ns']),
               'POST_envelope':(retained['close_ns'],fault['monotonic_ns'])}
    for phase, (lo,hi) in windows.items():
        observers[phase] = {'from_get_ns':[lo-start,hi-start]}
        for role in ('irq','health'):
            rows = observers[role]['samples']
            observers[phase][role+'_rpc_ns'] = [x['rpc_ns'] for x in rows if
                x['send_from_get_ns'] >= lo-start and x['reply_from_get_ns'] <= hi-start]
    return dict(observers=observers, pre_census_ns=rpc['pc_ns']-rpc['begin_ns'], pre_census_B=rpc['command_bytes'],
        post_census_limit_s=read(root/'gate.json')['plan']['census_max_s'], qualification=status, use='diagnostic only', files=counts, transfer=transfer,
        parent_sha256=PARENT, child_sha256=CHILD, owner_ms=timeline(root),
        from_end_ns=dict(census_failure=fault['monotonic_ns']-end,
            after_open=veto['begin_ns']-end, stop=pc['STOP']-end,
            app_remaining_at_failure=budget['application_end_ns']-fault['monotonic_ns']),
        first_fault=fault['frames'], after_veto={k:veto[k] for k in ('exit_code','edge','reason')},
        before_get_only=pair(*map(reduced, edges)),
        wider_storage=counters(*bounds), client_before_to_outer_after=counters(frame(edges[1]),bounds[1]),
        idle_to_idle_storage=counters(frame(pre[1]),frame(pre[2])),
        after_to_idle=counters(bounds[1],frame(pre[2])),
        idle_to_idle_system=system(pre[1],pre[2]),
        client_before_to_idle_system=system(edges[1],pre[2]),
        pre_client_system=system(*edges),
        same_boot=True, tcp_edges=len(read(child/'endpoint-pair.json')['rows']),
        progress_KiB=[int(x.split()[1]) for x in (root/'hooks.log').read_text().splitlines()
                      if x.startswith('progress ')])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--payload', type=Path)
    print(json.dumps(inspect(**vars(parser.parse_args())), indent=2, sort_keys=True))
