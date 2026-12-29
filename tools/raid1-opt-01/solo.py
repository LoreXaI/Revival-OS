#!/usr/bin/env python3
"""Read-only reduction of one native check plateau. CPU ticks use USER_HZ=100."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
from custody import idle, need, timeline, verify

REFERENCE = '64b4d4ee0208acbb3140aecacf90b36c80b67763c2b0fc75573862974b0dd871'
FREEZE = 'f2b6d2bfe0ee41b5b305ab2f65b485cbaf7821d2dd1073d86c45b81bd99e7563'


def diff(a, b):
    return [y-x for x,y in zip(a,b,strict=True)]


def segment(a,b):
    ticks = diff(a['cpu'][:8],b['cpu'][:8])
    busy = sum(ticks)-ticks[3]-ticks[4]
    span = b['uptime']-a['uptime']
    need(min(ticks)>=0 and sum(ticks)>0 and span>0, 'clock or CPU counters')
    return dict(span_s=span, ticks=ticks, busy_pct=100*busy/sum(ticks),
                iowait_pct=100*ticks[4]/sum(ticks), busy_ms=busy*10)


def plateau(a,b):
    result = segment(a,b)
    dose = (b['done_kib']-a['done_kib'])/1024
    span = result['span_s']
    need(dose>0, 'no progress')
    members = []
    for x,y in zip(a['members'], b['members'], strict=True):
        d = diff(x['stat'],y['stat'])
        need(d[0]>0 and d[2]>0 and d[4]==d[6]==0, 'member I/O')
        members.append(dict(read_ops=d[0], merged=d[1], read_sectors=d[2],
                            mean_KiB=d[2]/(2*d[0]), mean_queue=d[10]/(1000*span),
                            busy_pct=d[9]/(10*span)))
    reads = sum(m['read_ops'] for m in members)
    irq = {k:b['irq'][k]-a['irq'][k] for k in ('storage','eth','total')}
    result.update(dose_MiB=dose, rate_MiB_s=dose/span, cpu_ms_MiB=result['busy_ms']/dose,
                  progress_KiB=[a['done_kib'],b['done_kib']], irq=irq, reads=reads,
                  storage_irq_MiB=irq['storage']/dose, reads_MiB=reads/dose,
                  balance_pct=100*(sum(m['read_sectors'] for m in members)/(4096*dose)-1),
                  members=members)
    return result


def reduce_frames(rows):
    need(len(rows)==9, 'plateau sample count')
    need(len({f['total_kib'] for f in rows})==1 and rows[0]['total_kib']>0, 'capacity')
    for f in rows:
        need(f['coherent'] and f['guard_verified'] and f['sync_action']=='check' and
             f['smb_nfs_connections']==[0,0] and f['forced_shutdown']==f['ext4_errors']==
             f['degraded']==f['mismatch_cnt']==0 and len(f['members'])==2 and all(
                 m['state']=='in_sync' and m['fresh'] and 0<m['temperature_c']<50 for m in f['members']),
             'active guards')
        need(all(f['array_stat'][i]==rows[0]['array_stat'][i] for i in (0,2,4,6)),
             'logical volume I/O')
    intervals = [plateau(x,y) for x,y in zip(rows,rows[1:])]
    total = plateau(rows[0],rows[-1])
    need(total['span_s']>=40 and max(x['span_s'] for x in intervals)<=9 and
         abs(total['balance_pct'])<=2,'span, cadence or balance')
    return dict(total=total, halves=[plateau(rows[0],rows[4]),plateau(rows[4],rows[-1])],
                intervals=intervals, max_sample_s=max(f['uptime_end']-f['uptime'] for f in rows))


def summary(root,pin,tag):
    count = verify(root,pin)
    def read(name):
        return json.loads((root/(name+'.json')).read_bytes())
    gate = read('gate')
    plan = gate['plan']
    need(gate['id']==root.name and all(gate[k] is True for k in (
        'authorizes_load','authorization','bench_stop_confirmed')) and
        plan['samples']==[2,9,2] and plan['limits_change'] is False and
        plan['concurrent_client'] is False, 'profile')
    if tag=='REF':
        need(pin==REFERENCE, 'reference archive')
    else:
        need(plan['variant']==tag and gate['a_freeze_sha256']==FREEZE and
             sha256((Path(__file__).parent/'PLAN.md').read_bytes()).hexdigest()==FREEZE,'frozen variant')
    ctrl = read('controller')
    result = read('result')
    need(result.get('remote_cleanup_verified') and result.get('timing_eligible') and
         result['state']=='released' and ctrl['verified'] and ctrl['final']=='cancelled_verified'
         and ctrl['status']==0 and not ctrl['issues'] and ctrl['stop_reasons']==['STOP'], 'custody')
    before, after = idle(root,'before'),idle(root,'after')
    active = list(map(json.loads,(root/'check.jsonl').read_bytes().splitlines()))
    chain = before+active+after
    repeats = [f.get('discarded_passive_rc',0) for f in chain]
    need(all(x in (0,74,114) for x in repeats),'replaced proof')
    for f in chain:
        need(f.get('discarded_passive_rc',0)==0 or plan.get(
             'clean_republication_limit_per_passive_snapshot')==1, 'reader version')
    def signature(f):
        return (f['array_diskseq'],[m['diskseq'] for m in f['members']], f['sync_min'],
                f['sync_max'],f['sync_speed_min'],f['sync_speed_max'])
    need(all(f['boot_sha256']==plan['identity'] and signature(f)==signature(chain[0])
             for f in chain),'identity or limits')
    need(all(x['uptime']<=x['uptime_end']<y['uptime'] for x,y in zip(chain,chain[1:])), 'ordering')
    out = reduce_frames(active)
    for k,j in [('rate_MiB_s','mdstat_MiB_s'),('cpu_ms_MiB','global_busy_ms_per_check_MiB')]:
        need(abs(out['total'][k]-ctrl['measurement'][j])<1e-8,'monitor agreement')
    def edge(f):
        return dict(md=f['array_stat'][6], members=[m['stat'][6] for m in f['members']],
                    celsius=[m['temperature_c'] for m in f['members']])
    out.update(variant=tag, parent_sha256=pin, files=count, elapsed_ms=timeline(root),
               idle=[segment(*before),segment(*after)], writes_sectors_and_thermal=[
                   edge(f) for f in (before[-1],active[0],active[-1],after[0])],
               volume_KiB=active[0]['total_kib'], limits=[active[0][k] for k in
                   ('sync_min','sync_max','sync_speed_min','sync_speed_max')])
    if 'clean_republication_limit_per_passive_snapshot' in plan:
        need(all('discarded_passive_rc' in f for f in chain),'passive discard counters')
        out['passive_discard_codes']=repeats
        out['custody_discards']=(root/'hooks.log').read_text().count('passive-discarded ')
    return out


if __name__=='__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('archive',type=Path)
    cli.add_argument('sha256')
    cli.add_argument('variant',choices=['REF','C4','LDMIA'])
    args = cli.parse_args()
    print(json.dumps(summary(args.archive,args.sha256,args.variant),sort_keys=True,indent=2))
