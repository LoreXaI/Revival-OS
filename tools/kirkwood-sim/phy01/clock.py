# SPDX-License-Identifier: GPL-3.0-or-later
"""One sealed pre-GRO QD1 GET on a single PC clock. No live operations or fitting."""
import argparse
import csv
import json
from bisect import bisect_left
from collections import Counter
from hashlib import sha256
from itertools import pairwise
from pathlib import Path
from statistics import median

from phy01.transfer import PRIOR, PUBLIC, read
from qk01.eth06.f6_smb.extras94 import verify
from qk01.eth06.f6_smb.physical92 import MIB, admitted, pinned
from qk01.eth06.peer92.decode import decode
from qk01.eth06.peer92.receive94 import intervals
from qk01.eth06.peer92.replay import flow, join_ranges
from sim07c import ackclock, gro
from sim07c.bridge import check

OLD = '67918e52f2761070c91684f4becafa41f30a008f32c110a4aff63c4fe5e90b1d'


def prior(path):
    plan = read(path, PRIOR)
    for module in (ackclock, gro):
        src = Path(module.__file__)
        check(sha256(src.read_bytes()).hexdigest() == plan['source_sha256']['sim07c/' + src.name],
              'SIM-07C source')
    return plan['clock']


def groups(ts, spans, acks, limit):
    """Fixed-threshold variant of sim07c.ackclock.observed, retaining gaps in the denominator."""
    check(len(ts) == len(spans) and all(a < b for a,b in pairwise(ts)), 'RX clock')
    dates = [a[0] for a in acks]
    check(dates and dates[0] < ts[0] and dates == sorted(dates), 'ACK scope')
    dt = [b-a for a,b in pairwise(ts)]
    out = []
    for u,v in gro.cluster(dt, limit)[1:-1]:
        j = bisect_left(dates, ts[u])
        k = bisect_left(dates, ts[v])
        # Include the left endpoint and exclude the next group's start.
        n = v-u
        exact = (k == j+1 and acks[j-1][1] == spans[u][0]
                 and acks[j][1] == spans[v-1][1]
                 and acks[j][1]-acks[j-1][1] == n*gro.MSS
                 and dates[j] >= ts[v-1]
                 and all(a[1] == b[0] for a,b in pairwise(spans[u:v])))
        full = all(b-a == gro.MSS for a,b in spans[u:v])
        out.append((n, ts[v]-ts[u], exact, full))
    return out


def evaluate(rows, cfg):
    target = cfg['group_mode']
    count = Counter(n for n, *_ in rows)
    modes = sorted(n for n in count if count[n] == max(count.values()))
    exact = Counter(n for n, _, ok, _ in rows if ok)
    periods = [p for n,p,_,full in rows if n == target and full]
    fraction = exact[target]/count[target] if count[target] else None
    step = median(periods) if periods else None
    all_step = median(p for _,p,_,_ in rows) if rows else None
    enough = len(periods) >= cfg['min_groups_of_16']
    lo, hi = cfg['median_period_us']
    predicates = dict(mode=modes == [target],
                      period=lo*1000 <= step <= hi*1000 if enough else None,
                      exact_ack=fraction >= cfg['exact_ack_min_fraction']
                      if count[target] >= cfg['min_groups_of_16'] else None)
    return dict(groups=len(rows), size=dict(sorted(count.items())), modes=modes,
                exact_ack={n:exact[n] for n in sorted(count)}, exact_ack_fraction_16=fraction,
                all_median_ns=all_step, full_16_periods=len(periods), full_16_median_ns=step,
                predicates=predicates,
                matched=all(predicates.values()) if enough and len(modes)==1 else None)


def project(series, cfg):
    """series contains one (timestamps, byte spans, [time, cumulative ACK]) per READ."""
    check(len(series)==49 and cfg['interior_only'], 'READ count')
    result = {}
    for limit in (cfg['cluster_ns'],8000,16000,32000):
        slices = [groups(*r, limit) for r in series]
        summary = evaluate([g for r in slices for g in r], cfg)
        if limit == cfg['cluster_ns']:
            result['fixed'] = summary
            result['reads'] = [dict(read=i, groups=len(part),
                n16=sum(n==16 for n, *_ in part),
                exact16=sum(n==16 and ok for n,_,ok,_ in part))
                for i,part in enumerate(slices,1)]
        else:
            result.setdefault('sensitivity_only', {})[str(limit)] = {
                k:summary[k] for k in ('groups','size','exact_ack_fraction_16','full_16_median_ns')}
    return result


def metadata(obs, wire, pair):
    check(obs['observer'] is True and obs['status']=='pass' and obs['application_pass'] is True,
          'observation status')
    check(obs['coverage']['physical_leg_sha256'] == wire['server_tcp_sha256']
          != wire['client_tcp_sha256'], 'proxy leg')
    meta = obs['capture']
    before, after = obs['offloads_before'], obs['offloads_after']
    check(before['gro']==after['gro']=='on' and before['sha256']==after['sha256'],
          'offload drift')
    check(before['monotonic_ns'] <= meta['ready']['monotonic_ns']
          < meta['stopped']['monotonic_ns'] <= after['monotonic_ns'], 'coverage clock')
    check(meta['ready']['hooks']==['napi_gro_receive_entry','net_dev_start_xmit']
          and meta['ready']['filter']=='one outbound SYN', 'hooks')
    check(len(pair)==2 and all(r['nas']['tcp']['snd_mss']==gro.MSS for r in pair), 'MSS')
    tcp = pair[0]['pc']['tcp']
    check(all(r['pc']['tcp']['local_port']==tcp['local_port'] and
              r['pc']['tcp']['peer_port']==tcp['peer_port']==1445 for r in pair), 'socket')
    return meta, tcp['local_port']


def observations(packets, lane, start, row):
    spans = intervals(lane)
    check(len(spans)==49 and row['peak_reads']==1 and row['window_B']==row['cap_B']==MIB,
          'GET shape')
    client, server = flow(packets, block=None)
    check(server['unique_B']==lane['total_B'] and not server['open_gap'], 'incomplete stream')
    data = [e for e in server['events'] if e['payload_B']]
    check(all(e['payload_B']<=gro.MSS and e['gso']<=1 for e in data), 'aggregation')
    ack = [(e['ns'],e['ack']) for e in client['events'] if e['ack'] is not None]
    series = []
    delta = packets[0]['ns']-start
    # Match by TCP byte ranges, including out-of-order data. Never sort by sequence.
    for (lo,hi), parts, submit, sink in zip(spans, join_ranges(server,spans),
                                             row['submit_ns'],row['delivery_ns'],strict=True):
        check(hi-lo==gro.SIZE and parts, 'frame')
        events = [server['events'][j] for j,_,_ in sorted(parts)]
        check(all(lo<=e['seq']<e['end']<=hi for e in events), 'frame crossing')
        ts = [e['ns'] for e in events]
        check(submit<=ts[0]+delta<=ts[-1]+delta<=sink, 'submission/delivery')
        series.append((ts,[(e['seq'],e['end']) for e in events],ack))
    return series, dict(rx_payload_B=server['payload_B'], repeated_B=server['repeated_B'],
                        data_events=len(data), dsack=client['dsack_packets'],
                        sack=sum(bool(e['sack']) for e in client['events']))


def check_binding(index, result, plan, obs, name, pin, child_gate, historical):
    """Match the sole ON session. The PHY-01 form includes all child seals in the parent."""
    if historical:
        check(result['status']=='pass' and result['cases'][1]==dict(
            id=name, manifest_sha256=pin, status='pass')
            and index['on-gate.json']==child_gate, '94 chain')
    else:
        check(result['status']=='complete' and result['windows'][1]==obs
              and [r['mode'] for r in result['windows']]==['off-before','on','off-after']
              and all(r['status']=='pass' and r['application_pass'] is True
                      and r['observer']==(r['mode']=='on') for r in result['windows']),
              'OFF/ON/OFF incomplete')
        check(obs['id']==name and obs['mode']=='on' and obs['observer_reaped'] is True
              and obs['manifest_sha256']==index[name+'/manifest.json']==pin
              and obs['child_gate_sha256']==index[name+'/gate.json']==child_gate,
              'nested ON binding')
    for side in ('before','after'):
        check(index['on-ethtool-'+side+'.txt']==obs['offloads_'+side]['sha256']
              ==plan['offload_snapshot_sha256'] and plan['gro']=='on', 'offload witness')


def replay(block, block_sha256, session, session_sha256, prior_path=PUBLIC/'prior.json',
           observer='on-observer.json', capture='capture.bin'):
    cfg = prior(prior_path)
    for root in block, session:
        check(not root.is_symlink() and (root/'manifest.json').is_file(), 'archive')
    index = verify(block, block_sha256)
    files = verify(session, session_sha256)
    def member(root, pins, name):
        check(name in pins and Path(name).name==name and not (root/name).is_symlink(), 'leaf')
        return pinned(root/name,pins[name])
    def get(name):
        return json.loads(member(session,files,name))
    obs = json.loads(member(block,index,observer))
    raw = member(block,index,capture)
    historical = index[capture]==OLD
    if not historical:
        check(session.resolve().parent==block.resolve(), 'session outside PHY-01 block')
    check_binding(index, json.loads(member(block,index,'result.json')),
                  json.loads(member(block,index,'gate.json'))['plan'],
                  obs,session.name,session_sha256,files['gate.json'],historical)
    wire = get('wire.json')
    meta, port = metadata(obs, wire, get('endpoint-pair.json')['rows'])
    packets, timers = decode(raw,meta,port)
    check(not timers and [p['kind'] for p in packets if p['flags']&2]==[2,1], 'handshake')
    row = admitted(session,session_sha256,MIB,MIB)
    trace = member(session,files,'get.csv').decode('ascii').splitlines()
    start = int(next(csv.DictReader(trace))['start_ns'])
    series, counts = observations(packets,wire['lanes']['server_to_client'],start,row)
    check(counts['rx_payload_B']==obs['coverage']['rx_tcp_bytes_including_retransmissions'],
          'capture volume')
    return dict(schema='phy01-clock-v1', historical=historical,
                prior_sha256=PRIOR, block_sha256=block_sha256, session_sha256=session_sha256,
                capture_sha256=index[capture], observer_sha256=index[observer], fit_allowed=False,
                profile_check_external=True, cluster_ns=cfg['cluster_ns'], coverage=counts,
                **project(series,cfg))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('block','session'):
        parser.add_argument('--'+name, required=True, type=Path)
        parser.add_argument('--'+name+'-sha256', required=True)
    parser.add_argument('--prior',type=Path,default=PUBLIC/'prior.json')
    parser.add_argument('--observer',default='on-observer.json')
    parser.add_argument('--capture',default='capture.bin')
    a = vars(parser.parse_args())
    print(json.dumps(replay(prior_path=a.pop('prior'), **a),indent=2,sort_keys=True,allow_nan=False))
