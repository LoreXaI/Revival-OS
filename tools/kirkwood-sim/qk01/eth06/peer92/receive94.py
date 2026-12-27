# SPDX-License-Identifier: GPL-3.0-or-later
"""Join TCP by byte range to observed encrypted SMB frames, receiver only."""
import csv
import json
import sys
from pathlib import Path

from .decode import decode
from .replay import flow, join_ranges
from .reduce93 import repetitions, summarize
from ..analysis import require
from ..f6_smb.extras94 import verify, SEAL as PRIOR, contrast
from ..f6_smb.physical92 import admitted, MIB


def intervals(lane):
    """Include the four-byte transport header and, if present, the transform."""
    pos=0
    data=[]
    for off,kind,n,begin,end in lane['frames']:
        require(off==pos and kind in ('plain','transform') and end>=begin,'wire layout')
        pos+=4+n+(52 if kind=='transform' else 0)
        if n>MIB:
            require(kind=='transform' and n==MIB+80,'encrypted 1 MiB READ')
            data.append((off,pos))
    require(pos==lane['total_B'],'wire coverage')
    return data


def holes(events, offset):
    """Report observed disjoint forward gaps. Filling bytes have no retransmission label."""
    high=0
    pending=[]
    for e in events:
        if e['seq']>high:
            pending.append((high,e['seq'],e['ns']))
        high=max(high,e['end'])
    out=[]
    for lo,hi,t in pending:
        chunks=[(max(e['seq'],lo),min(e['end'],hi),e['ns']) for e in events
                if e['ns']>=t and e['seq']<hi and e['end']>lo]
        edge=lo
        first=last=None
        count=0
        # Track the union of arriving bytes even when a later part arrives first.
        pieces=[]
        for a,b,ns in chunks:
            if first is None:
                first=ns
            pieces.append((a,b))
            count+=1
            for x,y in sorted(pieces):
                if x>edge:
                    break
                edge=max(edge,y)
            if edge==hi:
                last=ns
                break
        require(last is not None,'unfilled hole')
        out.append(dict(start=lo,end=hi,size_B=hi-lo,t_ns=t+offset,
                        first_fill_ns=first-t,complete_ns=last-t,fill_events=count))
    return out


def view(packets,lane,start,row):
    spans=intervals(lane)
    require(row['peak_reads']==1 and len(spans)==len(row['delivery_ns']),'serial delivery')
    client,server=flow(packets,[start+n for n in row['delivery_ns']],block=None)
    require(server['unique_B']==lane['total_B'] and not server['open_gap'],'server bytes')
    offset=packets[0]['ns']-start
    data=[e for e in server['events'] if e['payload_B']]
    acks=[e for e in client['events'] if e['ack'] is not None]
    sacks=[dict(t_ns=e['ns']+offset,ack=e['ack'],blocks=e['sack'],dsack=e['dsack'])
           for e in acks if e['sack']]
    seq=[]
    high=0
    for e in data:
        if e['seq']>high or e['repeated_B'] or 'all_gaps_closed_ns' in e:
            seq.append(dict(t_ns=e['ns']+offset,start=e['seq'],end=e['end'],
                            forward_jump_B=max(0,e['seq']-high),repeat_B=e['repeated_B'],
                            gaps_closed_ns=e.get('all_gaps_closed_ns')))
        high=max(high,e['end'])
    out=[]
    prev=0
    for i,parts in enumerate(join_ranges(server,spans)):
        sink=row['delivery_ns'][i]
        sent=row['submit_ns'][i]
        # Include only events up to this sink for its last-byte timing.
        sample=sorted(server['events'][j]['ns']+offset for j,_,_ in parts
                      if server['events'][j]['ns']+offset<=sink)
        require(sample and sample[0]>=sent,'same host clock or stream mismatch')
        out.append(dict(read=i+1,range_B=spans[i],gap_ns=sink-prev,
                        until_data_ns=sample[0]-sent,first_to_last_ns=sample[-1]-sample[0],
                        last_to_sink_ns=sink-sample[-1],
                        longest_silence_ns=max((v-u for u,v in zip(sample,sample[1:])),default=0),
                        overlaps=sum(server['events'][j]['repeated_B']>0 for j,_,_ in parts),
                        sacks=sum(prev<s['t_ns']<=sink for s in sacks)))
        prev=sink
    return dict(holes=holes(data,offset),observed_server_B=server['unique_B'],overlap_B=server['repeated_B'],
                repeated_events=server['overlap_packets'],data_events=len(data),
                max_payload_B=max(e['payload_B'] for e in data),
                multi_gso=sum(e['gso']>1 for e in data),
                ack_delay_ns=summarize([e['to_ack_ns'] for e in data if e['to_ack_ns'] is not None]),
                ack_win_raw=summarize([e['win_raw'] for e in acks]),
                zero_windows=sum(e['win_raw']==0 for e in acks),
                gaps_ns=summarize([e['all_gaps_closed_ns'] for e in data if 'all_gaps_closed_ns' in e]),
                sack_events=sacks,dsack_count=client['dsack_packets'],sequence=seq,
                client_repeats=repetitions(client,server,offset),server_dsacks=server['dsack_packets'],
                delivery=out,fit_allowed=False)


def read(root,seal,meta,raw):
    row=admitted(root,seal,MIB,MIB)
    ends=json.loads((root/'endpoint-pair.json').read_bytes())['rows']
    tcp=ends[0]['pc']['tcp']
    require(tcp['peer_port']==1445 and meta['ready']['hooks']==[
        'napi_gro_receive_entry','net_dev_start_xmit'],'real peer')
    packets,timers=decode(raw,meta,tcp['local_port'])
    require(not timers,'receiver observation')
    lane=json.loads((root/'wire.json').read_bytes())['lanes']['server_to_client']
    with (root/'get.csv').open() as f:
        start=int(next(csv.DictReader(f))['start_ns'])
    return view(packets,lane,start,row)


def replay(base):
    block=base/'eth06-f6-92-p4-igb-01'
    pin='70ad5adce723690b297aac04f107aa3a9ada70d7886b09f5ada72c1eafe555ec'
    hashes=verify(block,pin)
    plan=json.loads((block/'gate.json').read_bytes())['plan']
    result=json.loads((block/'result.json').read_bytes())
    require(result['status']=='pass' and plan['quintet_sha256']==PRIOR and
            plan['gro']=='on' and not plan['fit_allowed'],'experiment')
    prior=PRIOR
    rows=[]
    for slot,spec,case in zip(('off-before','on','off-after'),plan['windows'],result['cases'],strict=True):
        root=base/case['id']
        active=slot=='on'
        require(case['status']=='pass' and spec['mode']==slot and
                spec['session_id']==case['id'] and spec['variant']=='direct120'
                and spec['pc_observer']==active and spec['window']==spec['cap']==MIB,'arm')
        seal=case['manifest_sha256']
        files=verify(root,seal)
        gate=json.loads((root/'gate.json').read_bytes())
        require(hashes[slot+'-gate.json']==files['gate.json'] and
                gate['plan']['prior_window_sha256']==prior and
                gate['plan']['block_gate_sha256']==hashes['gate.json'] and
                json.loads((root/'result.json').read_bytes())['gate_sha256']==files['gate.json'],'chain')
        prior=seal
        obs=json.loads((block/(slot+'-observer.json')).read_bytes())
        require(obs['observer']==active and obs['status']=='pass' and obs['application_pass'],'attachment')
        for side in ('before','after'):
            snap=obs['offloads_'+side]
            require(snap['gro']=='on' and snap['sha256']==plan['offload_snapshot_sha256']
                    ==hashes[slot+'-ethtool-'+side+'.txt'],'native features')
        rows.append(dict(admitted(root,seal,MIB,MIB),manifest_sha256=seal))
        if active:
            meta=obs['capture']
            series=read(root,seal,meta,(block/'capture.bin').read_bytes())
            series['counters']=meta['stopped']['counters']
            series['drop_count']=meta['stopped']['drop_count']
            require(obs['coverage']['physical_leg_sha256']==
                    json.loads((root/'wire.json').read_bytes())['server_tcp_sha256'],'proxy leg')
    return dict(schema='eth06-receive94-v1',block_sha256=pin,windows=rows,observer=series,
                sensor_sha256=plan['physical_observer_sha256'],capture_sha256=hashes['capture.bin'],
                offloads_sha256=plan['offload_snapshot_sha256'],
                on_minus_off=[contrast(rows[1],rows[i]) for i in (0,2)],
                fit_allowed=False,selection_allowed=False)


if __name__=='__main__':
    print(json.dumps(replay(Path(sys.argv[1])),indent=2,sort_keys=True,allow_nan=False))
