# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrospective SMB TX episodes. Keep socket, proxy and receiver clocks distinct."""
from bisect import bisect_left
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from qk01.eth06.sustained import require
from sim07.network import ROOT, PINS as NETWORK, _read
from sim07.tcp import PINS as TCP, data

HISTORY = 'b0112d2966b92a9345865efab7bacc9fc1248b80df55faae64e8517274c686da'
WITNESS = "754bc197ed3c4f38fd7c807f1fb584b56eca8873f9413af00d55f247c411461a"
B2 = 'eth06-f6-92-d-b2'


def _sources():
    payload = (ROOT / 'live-92-v1/history.json').read_bytes()
    require(sha256(payload).hexdigest() == HISTORY, 'history')
    history = json.loads(payload)
    physical = _read('live-92-v1/physical')
    require(history['fit_allowed'] is physical['fit_allowed'] is False, 'retrospective')
    return history['rows'], physical, data('physical-94-v1/igb')


def _prefixes(events, reads):
    # First 11 x 64 KiB in each READ, last 64 KiB of progress before that mark.
    # Position selected after viewing READ 47. All metrics end before its gap.
    chunks = [e for e in events if e['payload_B']]
    out = []
    for row in reads:
        start, stop = row['range_B']
        marks = [start + n*65536 for n in (10, 11)]
        require(marks[1] < stop, 'prefix')
        times = [e['ns'] for e in chunks if e['seq'] < marks[1] and e['end'] > marks[0]]
        require(len(times) > 1 and times[-1] > times[0], 'prefix timing')
        out.append(dict(span_ns=times[-1]-times[0],
                        max_interval_ns=max(t-u for t, u in zip(times[1:], times)),
                        max_events_100us=max(1+i-bisect_left(times, t-100_000, 0, i+1)
                                            for i,t in enumerate(times))))
    return out


def extract(base):
    """Private verification only. Return relative intervals and counts."""
    from eth06.peer92.receive94 import decode, flow, read
    from eth06.f6_smb.physical92 import pinned
    _, physical, igb = _sources()
    ledger = next(x for x in physical['ledger'] if x['id'] == B2)
    root = base / ledger['kit'] / B2
    files = json.loads(pinned(root/'manifest.json', ledger['manifest_sha256']))
    ends = json.loads(pinned(root/'endpoint-pair.json', files['endpoint-pair.json']))
    pair = [r['nas']['tcp'] for r in ends['rows']]
    a, b = pair
    require(ends['status']=='complete' and a['cookie']==b['cookie'] and a['inode']==b['inode']
            and b['total_retrans'] - a['total_retrans'] == 526, 'B2 socket')
    result = dict(b2_pair_sha256=files['endpoint-pair.json'], b2_tcp_samples=len(pair),
                  b2_tcp_span_ns=b['sample_ns']-a['sample_ns'],
                  b2_rto_us=[x['rto'] for x in pair],
                  b2_recovery_ms=b['total_rto_time']-a['total_rto_time'])
    base = base / 'f6-p4-peer-diagnostic'
    block = base / 'eth06-f6-92-p4-igb-01'
    pin = igb['windows'][1]['manifest_sha256']
    session = base / igb['windows'][1]['id']
    files = json.loads(pinned(block/'manifest.json', igb['block_sha256']))
    meta = json.loads(pinned(block/'on-observer.json', files['on-observer.json']))['capture']
    raw = pinned(block/'capture.bin', igb['capture_sha256'])
    view = read(session, pin, meta, raw)
    require(all(v==igb['observer'][k] for k,v in json.loads(json.dumps(view)).items()), '94 replay')
    packets, timers = decode(raw, meta, meta['stopped']['client_port'])
    _, server = flow(packets, block=None)
    require(not timers and not view['overlap_B'] and
            len(view['holes'])==3 and all(view['delivery'][46]['range_B'][0]+11*65536
            < h['start'] < h['end'] <= view['delivery'][46]['range_B'][1]
            for h in view['holes']), '94 control prefixes')
    return dict(result, igb_capture_sha256=igb['capture_sha256'],
                prefixes=_prefixes(server['events'], view['delivery']))


def serialize(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def _counts(rows):
    observed = [r for r in rows if r['pc_ooo'] is not None]
    known = [r for r in rows if r['delta']['total_rto'] is not None]
    matched = [r for r in rows if r['original_segments'] is not None]
    def tx(r):
        return r['delta']['total_retrans']
    cells = Counter((tx(r)>0, r['pc_ooo']>0) for r in observed)
    total = sum(map(tx, rows))
    dose = sum(r['dose_MiB'] for r in rows)
    return dict(sockets=len(rows), gets=sum(len(r['gets']) for r in rows),
                positive=sum(tx(r)>0 for r in rows), retx=total,
                single_count=sum(tx(r)==1 for r in rows),
                dose_MiB=dose, retx_per_MiB=round(total/dose, 5),
                segment_coverage=len(matched),
                retx_per_10k_original=(round(10000*sum(map(tx, matched)) /
                    sum(r['original_segments'] for r in matched), 5) if matched else None),
                rto_coverage=len(known), rto=sum(r['delta']['total_rto'] for r in known) if known else None,
                paired=len(observed), both=cells[True,True], neither=cells[False,False],
                tx_only=cells[True,False], ooo_only=cells[False,True])


def _trace(row):
    require(row['peak_reads']==1 and row['reads']==49, 'Direct120 geometry')
    gaps=[t-p for p,t in zip([0]+row['delivery_ns'],row['delivery_ns'])]
    i=gaps.index(max(gaps))
    phases={k:v[i] for k,v in row['proxy'].items()}
    phases['recv_to_sink_ns']=row['delivery_ns'][i]-row['recv_ns'][i]
    phases['before_submit_ns']=row['submit_ns'][i]-(row['delivery_ns'][i-1] if i else 0)
    require(min(phases.values())>=0 and sum(phases.values())==gaps[i], 'gap decomposition')
    spans=row['proxy']['header_to_drain_ns']
    return dict(id=row['id'], credit_floor=row['credit_floor'], max_read=i+1,
                gap_ns=gaps[i], phases=phases, median_frame_ns=median(spans),
                second_largest_frame_ns=sorted(spans)[-2], max_frame_ns=max(spans),
                retx=row['tcp']['nas']['total_retrans'], rto=row['tcp']['nas']['total_rto'],
                pc_ooo=row['tcp']['pc']['rcv_ooopack'])


def _cluster(obs, prefixes):
    holes=obs['holes']
    start=holes[0]['t_ns']
    end=max(h['t_ns']+h['complete_ns'] for h in holes)
    require(max(h['t_ns'] for h in holes)<min(h['t_ns']+h['first_fill_ns'] for h in holes),
            'single overlapping episode')
    row, *rest = [r for r in obs['delivery'] if r['sacks']]
    require(row['read']==47 and not rest and len(prefixes)==49, 'READ mapping')
    target=prefixes[46]
    controls=prefixes[:46]+prefixes[47:]
    context={k:dict(value=v, median=median(c[k] for c in controls),
                    others_at_least=sum(c[k]>=v for c in controls)) for k,v in target.items()}
    return dict(read=row['read'], gap_ns=row['gap_ns'], first_to_last_ns=row['first_to_last_ns'],
                holes_B=[h['size_B'] for h in holes], duration_ns=end-start,
                jump_intervals_ns=[b['t_ns']-a['t_ns'] for a,b in zip(holes,holes[1:])],
                first_sack_after_jump_ns=obs['sack_events'][0]['t_ns']-start,
                sacks=row['sacks'], dsack=obs['dsack_count'], overlap_B=obs['overlap_B'],
                prefix_controls=context)


def report():
    rows, physical, igb = _sources()
    raw = (ROOT.parent / 'sim07/v2/witness.json').read_bytes()
    require(sha256(raw).hexdigest()==WITNESS, 'derived witness')
    witness = json.loads(raw)
    require(witness['igb_capture_sha256']==igb['capture_sha256'], '94 chain')
    strata=defaultdict(list)
    for r in rows:
        strata[r['stratum']].append(r)
    grouped={k:_counts(v) for k,v in sorted(strata.items())}
    pair=physical['admitted'][1:3]
    b2=pair[1]
    require(b2['id']==B2 and sum(
        r['pins'].get('endpoint-pair.json')==witness['b2_pair_sha256'] for r in rows)==1,
        'single B2')
    return dict(schema='sim07b-tx-1', fit_allowed=False,
                source_sha256=dict(history=HISTORY, physical=NETWORK['live-92-v1/physical'],
                                   igb=TCP['physical-94-v1/igb'], witness=WITNESS),
                historical=_counts(rows), strata=grouped,
                strata_with_both_states=sum(v['both']>0 and v['neither']>0 for v in grouped.values()),
                direct=[_trace(x) for x in pair+igb['windows']],
                b2={k:v for k,v in witness.items() if k.startswith('b2_')},
                igb=_cluster(igb['observer'],witness['prefixes']))


if __name__ == '__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--extract':
        sys.stdout.buffer.write(serialize(extract(Path(sys.argv[2]))))
    elif len(sys.argv)==1:
        sys.stdout.buffer.write(serialize(report()))
    else:
        raise SystemExit('usage: episodes [--extract ETH06_B]')
