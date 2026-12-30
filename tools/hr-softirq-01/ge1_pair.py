# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay two complete, opposite GE1 REF orders on DIAG with probes off.

python3 -B ge1_pair.py samples.json > report.json
The private exporter verifies source hashes, boot, scope, markers, nonce,
relay and return before filtering. The public replay checks their recorded
outcomes and recomputes counters and metrics. Positive contrasts are gains.
No arithmetic between clocks. No direct observation of refill or services.
"""
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
import re
import sys

import continuity
from ge1_replay import FIELDS, check, mib_bytes, gaps

RINGS = {'a': (128, 160, 256), 'b': (256, 160, 128)}
STAGES = ['0.transition', '0.dose', '1.dose', '2.transition', '2.dose',
          '3.dose', '4.transition', '4.dose', '5.dose', 'restore.transition']
EVENTS = (['ARMED', 'GO'] + ['READBACK', 'DRAINED'] * 6 +
          ['RECOVERY', 'RECOVERY_RESTORED', 'RESTORED', 'FINAL_OK'])
ERRORS = ('rx_errors', 'tx_errors', 'internal_mac_transmit_err', 'bad_frames_received',
          'bad_octets_received', 'mac_receive_error', 'bad_crc_event', 'bad_fc_received',
          'undersize_received', 'fragments_received', 'oversize_received', 'jabber_received')
COUNTERS = ('rx_discard', 'multicast_frames_received', 'rx_overrun', 'rx_dropped',
            'good_fc_received', 'fc_sent', *ERRORS)


def pin(s):
    return re.fullmatch('[a-f0-9]{64}', s) is not None


def natural(n):
    return type(n) is int and n >= 0


def windows(samples):
    """20 snapshots, 19 contiguous intervals. A reopen can change counters.
    Report the observed arithmetic only. Never repair a decrease as a wrap.
    """
    check(len(samples) == 20, 'MIB sample count')
    groups = {k:dict.fromkeys(COUNTERS, 0) for k in ('free','burst','transition','restore','outside')}
    records = {}
    last = 0
    for i, s in enumerate(samples):
        stage = STAGES[i//2]
        check(s['stage'] == stage and s['side'] == ('before','after')[i%2], 'MIB order')
        a, b = s['bracket_cs']
        check(natural(a) and natural(b) and last <= a <= b and (i or not a), 'MIB clock')
        last = b
        values = s['values']
        check(sha256(mib_bytes(values)).hexdigest() == s['sha256'] and pin(s['stamp_sha256']), 'MIB pin')
        for k, v in zip(FIELDS, values, strict=True):
            bits = 64 if k in ('good_octets_sent','good_octets_received') else 32
            check(natural(v) and v < 1<<bits, 'counter width')
        if not i:
            continue
        name = stage if i%2 else f'outside_{i//2}'
        group = ('outside' if not i%2 else 'restore' if stage == 'restore.transition' else
                 'transition' if stage.endswith('.transition') else ('free','burst')[int(stage[0])%2])
        d = {k:y-x for k,x,y in zip(FIELDS, samples[i-1]['values'], values, strict=True)}
        check(min(d.values()) >= 0, 'discontinuity')
        records[name] = {k:d[k] for k in COUNTERS}
        for k in COUNTERS:
            groups[group][k] += d[k]
    total = {k:samples[-1]['values'][i]-samples[0]['values'][i] for i,k in enumerate(FIELDS)
             if k in COUNTERS}
    check(all(sum(g[k] for g in groups.values()) == total[k] for k in COUNTERS), 'partition')
    return dict(by_window=groups, total=total, intervals=records)


def memory(data, rings):
    """All RAM counters are NAS-wide. The label is the preceding MIB bracket."""
    rows = []
    old = 128
    for stage, new in zip(STAGES[::3], (*rings,128), strict=True):
        x = data[stage]
        event = ('reopen_only' if stage=='0.transition' else 'restore_no_reopen') if old==new else 'resize'
        check((x['rx_from'],x['rx_to'],x['event']) == (old,new,event), 'transition')
        orders = []
        for s in (x['before'],x['after']):
            check(s['status']=='ok' and pin(s['sha256']) and set(s['kib'])=={'MemAvailable','Slab','SUnreclaim'}
                  and all(natural(v) for v in s['kib'].values()), 'RAM evidence')
            blocks = s['buddy_free_blocks_by_order']['0-Normal']
            check(len(blocks)==11 and all(natural(v) for v in blocks), 'buddy')
            orders.append(max((i for i,n in enumerate(blocks) if n), default=None))
        delta = {k:v-x['before']['kib'][k] for k,v in x['after']['kib'].items()}
        check(x['delta_kib']==delta, 'RAM delta')
        rows.append(dict(rx_from=old,rx_to=new,event=event,delta_kib=delta,highest_free_order=orders))
        old = new
    return rows


def spacing(row):
    starts = row['starts']
    if not row['index']%2:
        check(not starts, 'free')
        return None
    tx = row['tx']
    ends = list(accumulate(tx['gaps'], initial=tx['first']))[7::8]
    check(len(starts)==len(ends)==512 and all(natural(t) for t in starts), 'batch count')
    check(all(x<=y for x,y in zip(starts,ends)) and all(x<=y for x,y in zip(ends,starts[1:])), 'batch order')
    ns = sorted(b-a for a,b in zip(starts,starts[1:]))
    check(ns[0]>=10000000, 'catch-up')
    return {str(p):ns[(511*p-1)//100] for p in (50,95,99,100)}


def drain(row):
    """TCP_INFO on the same socket after the last enqueue and after draining."""
    earlier, later = row['enqueue'], row['sender']
    counters = ('total_retrans', 'dsack_dups', 'bytes_retrans', 'bytes_acked',
                'rwnd_limited_us', 'sndbuf_limited_us')
    delta = {}
    for k in counters:
        start, end = earlier['delta'][k], later['delta'][k]
        check(natural(start) and natural(end) and start <= end, 'drain counter')
        delta[k] = end-start
    before = {}
    for k in ('notsent_bytes', 'snd_wnd', 'unacked'):
        start, end = earlier['gauges'][k], later['gauges'][k]
        check(len(start) == len(end) == 2 and start[0] == end[0] and
              all(map(natural, start + end)), 'drain baseline')
        before[k] = start[1]
    return dict(at_enqueue=before, after_enqueue=delta,
                final_snd_wnd=later['gauges']['snd_wnd'][1],
                total_rwnd_limited_us=later['delta']['rwnd_limited_us'],
                nas_global_zero_adv=row['frame']['TcpExt']['TCPToZeroWindowAdv'])


def dose(row, i, cap, samples):
    mode = ('free','burst')[i%2]
    check((row['index'],row['mode'],row['cap'])==(i,mode,cap) and
          all(row[k] is True for k in ('drained','readback','full_match')) and row['health_rc']==0
          and len(row['sha256'])==4 and all(map(pin,row['sha256'])), 'custody')
    c, rx, tx, frame = (row[k] for k in ('rx_counters','rx','tx','frame'))
    check(all(natural(v) for v in c.values()) and not c['majflt'] and c['cpu_ns']>0 and
          c['reads']>=4096+c['shorts'] and 0<c['first_ns']<=rx['first'] and
          c['elapsed_ns']==rx['first']+sum(rx['gaps']) and len(rx['gaps'])==len(tx['gaps'])==4095, 'RX84')
    j = STAGES.index(f'{i}.dose')*2
    a, b = frame['bracket_cs']
    edges = [samples[j-1]['bracket_cs'][1], *a, *samples[j]['bracket_cs'],
             *samples[j+1]['bracket_cs'], *b, samples[j+2]['bracket_cs'][0]]
    check(len(edges)==10 and edges==sorted(edges) and c['elapsed_ns']<=(edges[6]-edges[3]+1)*10**7,
          'frame nesting')
    counters = {k:y-x for k,x,y in zip(FIELDS,samples[j]['values'],samples[j+1]['values'],strict=True)}
    check(all(frame['ge1'][k]>=counters[k] for k in FIELDS[:8]), 'outer bounds')
    ticks = frame['cpu_ticks']
    check(len(ticks)>=8 and all(map(natural,ticks)), 'CPU')
    busy = sum(ticks[k] for k in (0,1,2,5,6,7))
    sender, receiver = row['sender'], row['receiver']
    s, r = sender['delta'], receiver['delta']
    check(sender['drained'] is True and s['bytes_acked']>=2**28 and r['bytes_received']>=2**28 and
          all(sender['gauges'][k][1]==0 for k in ('unacked','notsent_bytes')) and
          all(natural(x) for x in (*s.values(), *r.values())), 'TCP')
    # Internal gaps in paced doses omit 511 scheduled batch boundaries.
    primary = 'internal' if i%2 else 'all'
    dist = gaps(rx)
    x = dist[primary]
    out = dict(index=i, cap=cap, mode=mode, primary=primary, receiver=dist,
               sender_spacing_ns=spacing(row), sender_enqueue=gaps(tx),
               first_ns=c['first_ns'],first_block_ns=rx['first'],
               delivered_MiB_s=256e9/c['elapsed_ns'], steady_MiB_s=(4095/16)*1e9/sum(rx['gaps']),
               process_ms_MiB=c['cpu_ns']/256e6, frame_ms_MiB=busy*10/256, frame_mem_kib=frame['mem_kib'],
               frame_irq31=frame['irq']['31'], frame_net_rx=frame['softirq']['NET_RX'],
               frame_softnet_drop=frame['softnet']['drop'], frame_missed=frame['ge1']['rx_missed_errors'],
               outer_errors={k:frame['ge1'][k] for k in ('rx_errors','tx_errors') if frame['ge1'][k]},
               segment_gap=s['data_segs_out']-r['data_segs_in'],
               dsack=s['dsack_dups'], rto=s['total_rto'], retrans=s['total_retrans'],
               sender_drain=drain(row), nas_ooo=r['rcv_ooopack'],
               retrans_GiB=4*s['total_retrans'], retrans_bytes=s['bytes_retrans'],
               host_loss_probes=row['peer_tcp_ext']['TCPLossProbes'],
               rx_discard_GiB=4*counters['rx_discard'], rx_overrun_GiB=4*counters['rx_overrun'],
               excess2_ms_GiB=x['tails'][2]['excess_ns']/250000, p99_ns=x['p99_ns'])
    return out


def lot(data, phase):
    rings = RINGS[phase]
    check(data['phase']==phase and data['fields']==FIELDS and data['keeper']==EVENTS
          and data['restored'] is True and len(data['rows'])==6, 'complete lot')
    check(set(data['pins']) == {'closure.json','nas-events','nas-hooks.log','peer_return',
                                'plan','receipts','relay','result'} and all(map(pin,data['pins'].values())), 'pins')
    counts = windows(data['mib'])
    doses = [dose(row,i,rings[i//2],data['mib']) for i,row in enumerate(data['rows'])]
    clean = not any(counts['total'][k] for k in ERRORS) and not any(d['outer_errors'] for d in doses)
    return dict(counts=counts,doses=doses,memory=memory(data['memory'],rings),mac_clean=clean)


def comparisons(a,b):
    # continuity.contrast uses reference spread and a two-tick floor for global CPU.
    def by_cap(series, mode):
        return {r['cap']:dict(r,mib=256,control=16,burst=8 if mode=='burst' else 0,
                              excess_2ms_ms_GiB=r['excess2_ms_GiB'],**r['receiver'])
                for r in series['doses'] if r['mode']==mode}

    pairs = []
    for mode in ('free','burst'):
        x,y = by_cap(a,mode), by_cap(b,mode)
        for cap in (160,256):
            metrics = continuity.contrast(x[128],x[cap],y[cap],y[128])
            pairs.append(dict(mode=mode,cap=cap,metrics=metrics))
    return pairs


def report(samples):
    check(samples['schema']=='hr-ge1-pair-v1' and samples['same_boot'] is True and
          samples['separate_sessions'] is True and samples['mode']=='REF' and
          samples['tx_ring']==512 and samples['installed_sha256']==
          '623eb081e12c80a18577ae5ca07ad11791b0f1f29759e9ea2ebdcd34d049267f', 'DIAG pair')
    a, b = [lot(samples[k],k) for k in ('a','b')]
    for k,v in samples['a']['pins'].items():
        check((samples['b']['pins'][k]==v)==(k in ('peer_return','receipts','relay')), 'receipt binding')
    for j in range(4):
        check(len({row['sha256'][j] for k in 'ab' for row in samples[k]['rows']})==12, 'duplicate receipt')
    compare = comparisons(a,b) if a['mac_clean'] and b['mac_clean'] else None
    return dict(a=a,b=b,comparison=compare,refill_failures=None,
                concurrent_service=None,automatic_selection=False)


if __name__=='__main__':
    data = json.loads(Path(sys.argv[1]).read_bytes())
    print(json.dumps(report(data),sort_keys=True,separators=(',',':'),allow_nan=False))

