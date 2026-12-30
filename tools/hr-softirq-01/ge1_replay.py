# SPDX-License-Identifier: GPL-3.0-or-later
"""HR-SOFTIRQ-01, first GE1 reference pair. Read local archives only.

export NAS_DIR PEER_DIR > samples.json     (requires tools/asym-01-phy)
report samples.json > report.json         (requires only adjacent continuity.py)
No cross-clock subtraction. Counter brackets include other traffic.
"""
import argparse
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
import re
import sys

import continuity

STAGES = ('0.transition', '0.dose', '1.dose', 'restore.transition')
KINDS = ('reopen128', 'free', 'burst', 'restore_no_reopen')
EVENTS = ['ARMED', 'GO', 'READBACK', 'DRAINED', 'DOSE', 'RECOVERY',
          'RECOVERY_RESTORED', 'RESTORED', 'FINAL_STOPPED']
# Linux H3 ethtool -S, order matters (first eight are software counters).
FIELDS = """rx_packets tx_packets rx_bytes tx_bytes rx_errors tx_errors rx_dropped tx_dropped
good_octets_received bad_octets_received internal_mac_transmit_err good_frames_received
bad_frames_received broadcast_frames_received multicast_frames_received frames_64_octets
frames_65_to_127_octets frames_128_to_255_octets frames_256_to_511_octets
frames_512_to_1023_octets frames_1024_to_max_octets good_octets_sent good_frames_sent
excessive_collision multicast_frames_sent broadcast_frames_sent unrec_mac_control_received
fc_sent good_fc_received bad_fc_received undersize_received fragments_received
oversize_received jabber_received mac_receive_error bad_crc_event collision late_collision
rx_discard rx_overrun""".split()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def pin(path):
    return sha256(path.read_bytes()).hexdigest()


def export(folder, peer):
    """Reuse the ASYM receiver, sender, marker, frame and TCP_INFO validation."""
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'asym-01-phy'))
    try:
        import ge1
        data = ge1.export(folder, peer, range(2))
    finally:
        sys.path.pop(0)
    # This extractor covers this one partial series, never a later continuation.
    result = json.loads((folder/'result.json').read_bytes())
    check(result['complete'] is False and result['restored'] is True and
          result['completed'] == [dict(index=0, cap=128, mode='free', verified=True,
                                       drained=True, mib_status='validated')], 'scope')
    check(json.loads((peer/'result.json').read_bytes()) ==
          dict(delivered=True, relay_retired=True, ge0_equivalent=True), 'receipt')
    leaves = json.loads((peer/'logs.json').read_bytes())
    check(leaves == {f"{i:02}-{r['mode']}.tx.json": r['sha256'][3]
                     for i, r in enumerate(data['rows'])}, 'sender pins')
    journal = [v.split() for v in (folder/'nas-events').read_text().splitlines()]
    names = [s[0] for s in journal]
    stamps = [int(s[1]) for s in journal]
    check(names == EVENTS and stamps == sorted(stamps)
          and all(s[2:] == ['1', '128'] for s in journal[2:4]), 'keeper')
    hooks = (folder/'nas-hooks.log').read_text().splitlines()
    check('GE1 LADDER RESTORED step=1 rx=128 tx=512 admin=1' in hooks
          and 'GE0_VETO storage protection-bits 1' in hooks, 'post or return')
    baseline = (folder/'nas-ring.baseline').read_bytes()
    markers = {f'step-1.{s}': f'{s} 1' for s in ('intent', 'reopen-attempt', 'done')}
    markers['restore-intent'] = 'restore-intent 1:0:0'
    check({f.name for f in folder.glob('nas-ladder.*')} ==
          {'nas-ladder.'+s for s in markers}, 'ladder')
    for leaf, stage in markers.items():
        check((folder/('nas-ladder.'+leaf)).read_bytes() == baseline +
              f'ge1-ladder-v1 {stage} 128 128\n'.encode(), 'transition')
    rows = []
    binding = None
    for i, row in enumerate(data['rows']):
        edge = row['edge']
        check(not edge['missing'], 'incomplete frame')
        pre = (folder/f'nas-rx.{i}.prepared').read_text().split()
        check(i == 0 or binding == pre[1:4], 'different scope')
        binding = pre[1:4]
        rc = 64 if i else 0
        check(f'GE1 DOSE index={i} cap=128 rc=0 after_frame_rc=0 post_state_rc=0 '
              f'post_health_rc={rc} mib_after_rc=0' in hooks, 'dose')
        if not i:
            check(all((folder/'00'/leaf).read_bytes() == (folder/('nas-'+leaf)).read_bytes()
                      for leaf in ('rx.0', 'rx.0.rc', 'rx.0.prepared', 'frame.0.before',
                                   'frame.0.after', 'mib.0.dose.before', 'mib.0.dose.after')),
                  'readback')
        raw = json.loads((folder/f'nas-rx.{i}').read_bytes().splitlines()[0])
        out = {k: row[k] for k in ('index', 'mode', 'cap', 'drained', 'sha256', 'starts',
                                    'rx', 'tx', 'sender', 'receiver', 'enqueue', 'peer_tcp_ext')}
        out.update(health_rc=rc, readback=i == 0, full_match=raw['verified'],
                   rx_counters={k: raw[k] for k in ('elapsed_ns', 'first_ns', 'cpu_ns', 'majflt',
                                                   'reads', 'shorts', 'user_us', 'system_us')},
                   frame={k: edge[k] for k in ('ge1', 'softnet', 'softirq', 'irq', 'cpu_ticks',
                                                'TcpExt', 'envelope_ms', 'mem_kib')})
        rows.append(out)
    mib = []
    for stage in STAGES:
        for side in ('before', 'after'):
            src = folder/f'nas-mib.{stage}.{side}'
            text = src.read_bytes()
            counts = dict(re.findall(rb'^     ([a-z0-9_]+): ([0-9]+)$', text, re.M))
            values = [int(counts[k.encode()]) for k in FIELDS]
            check(text == mib_bytes(values), 'MIB format')
            clock = src.with_suffix(src.suffix+'.stamp')
            stamp = clock.read_text().split()
            check(len(stamp) == 2 and all(re.fullmatch(r'\d+\.\d{2}', t) for t in stamp), 'clock')
            if not mib:
                zero = int(stamp[0].replace('.', ''))
            mib.append(dict(stage=stage, side=side, values=values, sha256=pin(src),
                            bracket_cs=[int(t.replace('.', ''))-zero for t in stamp],
                            stamp_sha256=pin(clock)))
    for row in rows:
        i = row['index']
        row['frame']['bracket_cs'] = []
        for side in ('before', 'after'):
            lines = (folder/f'nas-frame.{i}.{side}').read_text().splitlines()
            row['frame']['bracket_cs'].append(
                [int(lines[j].split()[-1].replace('.', ''))-zero for j in (0,-1)])
    pins = dict(data['pins'], result=pin(folder/'result.json'), plan=pin(folder/'plan.json'),
                receipts=pin(peer/'logs.json'), peer_return=pin(peer/'result.json'))
    return dict(schema='hr-ge1-ref-01-v1', rows=rows, keeper=names, pins=pins,
                restored=True, fields=FIELDS, mib=mib)


def mib_bytes(values):
    return ('NIC statistics:\n'+''.join(f'     {k}: {v}\n' for k,v in
            zip(FIELDS,values,strict=True))).encode()


def differences(samples):
    check(len(samples) == 8, 'four separate windows')
    prev = None
    steps = {}
    for j,s in enumerate(samples):
        check((s['stage'],s['side']) == (STAGES[j//2],('before','after')[j%2]), 'order')
        a,b = s['bracket_cs']
        check(type(a) is type(b) is int and (a == 0 if not j else a >= last)
              and 0 <= a <= b, 'overlapping acquisition')
        last = b
        vals = s['values']
        check(sha256(mib_bytes(vals)).hexdigest() == s['sha256'], 'MIB digest')
        for k,v in zip(FIELDS,vals,strict=True):
            bits = 64 if k in ('good_octets_sent','good_octets_received') else 32
            check(type(v) is int and 0 <= v < 1<<bits, 'counter width')
        if prev is not None:
            delta = {k:y-x for k,x,y in zip(FIELDS,prev,vals,strict=True)}
            check(min(delta.values()) >= 0, 'counter discontinuity')
            name = KINDS[j//2] if j%2 else f'outside_{j//2}'
            steps[name] = dict(delta=delta, bracket_cs=[samples[j-1]['bracket_cs'],[a,b]],
                               good_minus_driver=delta['good_frames_received']-delta['rx_packets'])
        prev = vals
    return steps


def gaps(trace):
    # The free dose carries the identical ordinal mask as a phase control.
    measured = continuity.measure(trace['gaps'],trace['first'],burst=8)
    return {k:{name:v for name,v in measured[k].items() if name in
               ('n','median_ns','p95_ns','p99_ns','p999_ns','max_ns','tails')}
            for k in ('all','internal','boundary')}


def report(data):
    check(data['schema']=='hr-ge1-ref-01-v1' and data['fields']==FIELDS
          and data['restored'] is True and data['keeper']==EVENTS, 'series')
    steps = differences(data['mib'])
    check(len(data['rows'])==2, 'two doses')
    check(all(re.fullmatch('[a-f0-9]{64}',p) for p in data['pins'].values()), 'pins')
    doses=[]
    for i,row in enumerate(data['rows']):
        mode=('free','burst')[i]
        check((row['index'],row['mode'],row['cap'])==(i,mode,128) and row['full_match'] is True
              and row['health_rc']==(64 if i else 0) and row['readback'] is (i==0)
              and row['drained'] is (i==0), 'eligibility')
        c,rx,tx=row['rx_counters'],row['rx'],row['tx']
        check(all(type(t) is int and t>=0 for t in c.values()) and not c['majflt']
              and c['reads']>=4096+c['shorts'] and 0<c['first_ns']<=rx['first']
              and c['elapsed_ns']==rx['first']+sum(rx['gaps']) and c['cpu_ns']>0, 'RX84')
        check(len(rx['gaps'])==len(tx['gaps'])==4095, 'block count')
        s=row['starts']
        check(len(s)==512*i and all(type(t) is int and t>=0 for t in s), 'batches')
        cadence=None
        if s:
            ends=list(accumulate(tx['gaps'],initial=tx['first']))[7::8]
            check(all(a<=b for a,b in zip(s,ends)) and all(a<=b for a,b in zip(ends,s[1:])),
                  'enqueue chronology')
            steps_ns=sorted(y-x for x,y in zip(s,s[1:]))
            check(steps_ns[0]>=10000000, 'catch up')
            cadence={str(p):steps_ns[(511*p-1)//100] for p in (50,95,99,100)}
        a,b=row['sender']['delta'],row['receiver']['delta']
        check(row['sender']['drained'] is True and a['bytes_acked']>=2**28
              and b['bytes_received']>=2**28, 'incomplete socket')
        frames = row['frame']['bracket_cs']
        bracket = [*frames[0], *steps[mode]['bracket_cs'][0], *steps[mode]['bracket_cs'][1], *frames[1]]
        check(len(bracket)==8 and bracket==sorted(bracket) and
              bracket[0] >= data['mib'][2*i+1]['bracket_cs'][1] and
              bracket[-1] <= data['mib'][2*i+4]['bracket_cs'][0], 'frame nesting')
        check(c['elapsed_ns'] <= (bracket[5]-bracket[2]+1)*10000000, 'outside MIB')
        check(row['sender']['gauges']['unacked'][1]==0 and
              row['sender']['gauges']['notsent_bytes'][1]==0, 'TCP drain')
        ticks=row['frame']['cpu_ticks']
        check(len(ticks)>=8 and all(type(v) is int and v>=0 for v in ticks), 'CPU')
        busy=sum(ticks[k] for k in (0,1,2,5,6,7))
        mx=steps[mode]['delta']
        for k in FIELDS[:8]:
            check(row['frame']['ge1'][k]>=mx[k], 'narrow counters outside frame')
        diff={k:row['frame']['ge1'][k]-mx[k] for k in FIELDS[:8]}
        doses.append(dict(index=i,mode=mode,formal='excluded-post' if i else 'admitted',
                          full_match=True,keeper_readback=row['readback'],keeper_drained=row['drained'],
                          post_health_rc=row['health_rc'],tcp_sender_drained=True,
                          delivered_MiB_s=256e9/c['elapsed_ns'],steady_MiB_s=(4095/16)*1e9/sum(rx['gaps']),
                          process_ms_MiB=c['cpu_ns']/256e6,frame_busy_ticks=busy,frame_ticks=sum(ticks[:8]),
                          frame_minus_mib=diff,irq31=row['frame']['irq']['31'],
                          segment_gap=a['data_segs_out']-b['data_segs_in'],
                          retrans=a['total_retrans'],retrans_bytes=a['bytes_retrans'],dsack=a['dsack_dups'],
                          rto=a['total_rto'],host_loss_probes=row['peer_tcp_ext']['TCPLossProbes'],
                          sender_spacing_ns=cadence,primary='internal' if i else 'all',
                          receiver=gaps(rx),sender_enqueue=gaps(tx)))
    return dict(doses=doses,windows=steps,restored=True)


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('action',choices=['report','export'])
    cli.add_argument('source',type=Path)
    cli.add_argument('peer',type=Path,nargs='?')
    args=cli.parse_args()
    if args.action=='export':
        if not args.peer:
            cli.error('export requires peer folder')
        result=export(args.source,args.peer)
        report(result)
    else:
        result=report(json.loads(args.source.read_bytes()))
    print(json.dumps(result,sort_keys=True,separators=(',',':'),allow_nan=False))
