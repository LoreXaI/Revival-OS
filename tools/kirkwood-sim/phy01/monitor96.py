"""PHY-01: read-only metric reduction for one MD interval. Never grants admission.
JSONL follows r4 md-sample.sh. Additional 96 fields are defined in MD96.md.
"""
import argparse
import hashlib
import json
import math
import re
from pathlib import Path
from statistics import median


def require(ok, label):
    if not ok:
        raise ValueError(label)


def uint(x):
    return type(x) is int and x >= 0


def real(x):
    return type(x) in (float, int) and math.isfinite(x) and x >= 0


def sub(a, b):
    require(uint(a) and uint(b) and b >= a, 'counter regression')
    return b-a


def statdiff(a, b, span):
    d = [sub(a[i], b[i]) if i != 8 else None for i in range(11)]
    return dict(read_ios=d[0], read_sectors=d[2], write_ios=d[4], write_sectors=d[6],
                read_ms_per_io=d[3]/d[0] if d[0] else None,
                end_in_flight=b[8], busy_pct=d[9]/(10*span), mean_queue=d[10]/(1000*span))


def frame(s, historic):
    action = s['sync_action']
    require(action in ('idle','check') and s['coherent'] is True, 'action or coherence')
    require(real(s['uptime']) and real(s['uptime_end']) and s['uptime_end'] >= s['uptime'], 'clock')
    require(all(uint(s[k]) and s[k] == 0 for k in ('ext4_errors','mismatch_cnt','degraded')), 'array')
    require(len(s['members']) == 2 and all(m['state']=='in_sync' and m['fresh'] is True
                                         for m in s['members']), 'member')
    seqs = (s['array_diskseq'], *(m['diskseq'] for m in s['members']))
    require(len(set(seqs)) == 3 and all(uint(n) and n>0 for n in seqs), 'generation')
    for stat in (s['array_stat'], *(m['stat'] for m in s['members'])):
        require(len(stat)>=11 and all(uint(v) for v in stat[:11]), 'io stats')
    require(len(s['cpu'])>=8 and all(uint(v) for v in s['cpu'][:8]), 'CPU')
    limits = (s['sync_speed_min'], s['sync_speed_max'])
    require(all(isinstance(x,str) and re.fullmatch(r'[1-9][0-9]* \((local|system)\)', x)
                for x in limits) and int(limits[0].split()[0]) < int(limits[1].split()[0]), 'limits')
    checkpoint = None
    if action=='check':
        require(uint(s['done_kib']) and uint(s['total_kib']) and
                0 <= s['done_kib'] <= s['total_kib'] and s['total_kib']>0, 'progress')
        require(s['sync_speed'] is None or uint(s['sync_speed']), 'speed')
        require(isinstance(s['sync_completed'],str), 'checkpoint absent')
        m = re.fullmatch('([0-9]+) / ([0-9]+)', s['sync_completed'])
        require(m and int(m[1]) <= int(m[2]) and int(m[2])//2 == s['total_kib'], 'checkpoint')
        checkpoint = int(m[1])
    else:
        require(s['sync_completed']=='none' and s['done_kib'] is None and
                s['total_kib'] is None and s['sync_speed'] is None, 'idle')
    boot = None
    if not historic:
        boot = s['boot_sha256']
        require(isinstance(boot,str) and re.fullmatch('[a-f0-9]{64}', boot), 'boot')
        require(s['guard_verified'] is True and uint(s['forced_shutdown']) and
                s['forced_shutdown']==0 and uint(s['sync_min']) and
                s['sync_min']==0 and s['sync_max']=='max', '96 guards')
    return (seqs,boot,action,limits,s['total_kib']),checkpoint


def reduce_window(samples, historic=False):
    require(len(samples)>=2,'short interval')
    state, checkpoint = frame(samples[0], historic)
    gaps, rates = [], []
    for a,b in zip(samples,samples[1:]):
        nxt, point = frame(b,historic)
        require(nxt==state, 'changed window')
        require(a['uptime_end'] < b['uptime'], 'overlapping acquisition')
        gap = b['uptime']-a['uptime']
        gaps.append(gap)
        if checkpoint is not None:
            sub(checkpoint,point)
            rates.append(sub(a['done_kib'],b['done_kib'])/(1024*gap))
            checkpoint = point
        for x,y in zip(a['cpu'][:8], b['cpu'][:8]):
            sub(x,y)
        for k in ('irq','softirq'):
            sub(a[k]['total'], b[k]['total'])
        for x,y in zip([a['array_stat']]+[m['stat'] for m in a['members']],
                       [b['array_stat']]+[m['stat'] for m in b['members']]):
            statdiff(x,y,gap)
    a,b = samples[0],samples[-1]
    span = b['uptime']-a['uptime']
    ticks = [y-x for x,y in zip(a['cpu'][:8],b['cpu'][:8])]
    require(sum(ticks)>0, 'empty CPU')
    active = sum(ticks)-ticks[3]-ticks[4]
    md = statdiff(a['array_stat'],b['array_stat'],span)
    disks = [statdiff(x['stat'],y['stat'],span) for x,y in zip(a['members'],b['members'])]
    estimates = [s['sync_speed'] for s in samples if s['sync_speed'] is not None]
    result = dict(schema='phy01-md-window-v1', historical=historic, diagnostic_only=True,
                  action=state[2], limits_KiB_s=state[3], span_s=span, observations=len(samples),
                  longest_gap_s=max(gaps), capture_width_max_s=max(s['uptime_end']-s['uptime'] for s in samples),
                  mdstat_MiB_s=None, kernel_median_MiB_s=median(estimates)/1024 if estimates else None,
                  cpu_ticks=ticks, busy_pct=100*active/sum(ticks), iowait_pct=100*ticks[4]/sum(ticks),
                  softirq_pct=100*ticks[6]/sum(ticks), irq_s=(b['irq']['total']-a['irq']['total'])/span,
                  softirq_s=(b['softirq']['total']-a['softirq']['total'])/span,
                  array=md, members=disks, mean_member_MiB=sum(d['read_sectors'] for d in disks)/4096)
    if rates:
        delta = b['done_kib']-a['done_kib']
        sectors = sum(d['read_sectors'] for d in disks)-md['read_sectors']
        result.update(progress_KiB=delta, mdstat_MiB_s=delta/1024/span,
                      checkpoint_sectors=checkpoint-frame(a,historic)[1],
                      balance_error_pct=100*(sectors/(4*delta)-1) if delta else None,
                      member_stalled=any(not d['read_sectors'] for d in disks),
                      stalled_segments=rates.count(0), segment_MiB_s=rates,
                      global_busy_ms_per_check_MiB=active*10*1024/delta if delta else None)
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('file', type=Path, help='one interval, no selection or trimming')
    p.add_argument('--sha256', required=True)
    p.add_argument('--historical', action='store_true', help='pre-96 archives only')
    args = p.parse_args()
    buf = args.file.read_bytes()
    require(hashlib.sha256(buf).hexdigest()==args.sha256, 'source digest')
    report = reduce_window([json.loads(r) for r in buf.splitlines()], args.historical)
    report['input_sha256'] = args.sha256
    print(json.dumps(report,indent=2,sort_keys=True,allow_nan=False))
