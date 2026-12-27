# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare guest TCP, QEMU's independent frame dump and receiver pre-GRO metadata."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import struct
import sys
import csv
import math
from .decode import decode
from .guest import header
from .replay import flow
from ..sustained.depth import ZERO
from .smb93 import PLAN
from ..analysis import require
from ..f6_smb.delivery92 import project

KERNEL='1db7203d22e39ff070b60020da94e7a8c74c65c5298cb6f013e3e176fb875176'
MODELS={'8139cp':'rtl8139','virtio-net':'virtio-net-pci'}
MIB=1<<20
FIELDS=('RetransSegs','TCPFastRetrans','TCPLossProbes','TCPLossProbeRecovery',
        'TCPTimeouts','TCPDSACKRecv','TCPDSACKOfoRecv','TCPSackRecovery',
        'TCPRenoRecovery','TCPSpuriousRTOs','TCPSpuriousRtxHostQueues',
        'TCPRACKReorder','TCPSACKReorder','TCPOFOQueue','TCPOFODrop',
        'TCPDSACKUndo','TCPDSACKIgnoredOld','TCPDSACKIgnoredNoUndo','TCPDSACKIgnoredDubious',
        'TCPRcvQDrop','InErrs','InCsumErrors')


def mib(snapshot):
    counters={}
    for file in ('net/snmp','net/netstat'):
        lines=[s for s in snapshot[file].splitlines() if s.startswith(('Tcp:', 'TcpExt:'))]
        prefix='Tcp:' if file=='net/snmp' else 'TcpExt:'
        require(len(lines)==2 and all(s.startswith(prefix) for s in lines),'proc headers')
        h,v=lines
        counters.update(zip(h.split()[1:],map(int,v.split()[1:]),strict=True))
    return counters


def change(a,b):
    return [v-u for u,v in zip(a,b,strict=True)]


def netstats(snapshot,who):
    line=snapshot['tap'] if who=='pc' else next(v for v in snapshot['net/dev'].splitlines() if 'eth0:' in v)
    return list(map(int,line.split(':')[1].split()))


def tap(path):
    sockets=defaultdict(list)
    with path.open('rb') as f:
        magic,_,_,_,_,snap,kind=struct.unpack('<IHHIIII',f.read(24))
        require(magic==0xa1b2c3d4 and kind==1,'pcap encoding')
        while hdr:=f.read(16):
            sec,usec,n,size=struct.unpack('<IIII',hdr)
            frame=f.read(n)
            require(14<=n==len(frame) and n<=snap and n<=size,'truncation')
            if frame[12:14]!=b'\x08\x00' or frame[23]!=6:
                continue
            off=14+(frame[14]&15)*4
            require(n>=off+20 and n>=off+4*(frame[off+12]>>4) and
                    14+int.from_bytes(frame[16:18],'big')<=size,'TCP header')
            src,dst=struct.unpack_from('!HH',frame,off)
            if 445 not in (src,dst):
                continue
            require(n>=off+(frame[off+12]>>4)*4,'tcp header truncated')
            side=int(src==445)
            sockets[dst if side else src].append(header(frame,side,(sec*1000000+usec)*1000))
    return sockets


def compare(packets,frames):
    def signature(r):
        return tuple(r[k] for k in ('kind','seq','ack','length','opts','flags','win'))
    result={}
    for side,key in ((1,'rx'),(2,'tx')):
        a=[signature(x) for x in frames if x['kind']==side]
        b=[signature(x) for x in packets if x['kind']==side]
        result[key]=dict(tap=len(a),bpf=len(b),same_order=a==b,
                         tap_only=sum((Counter(a)-Counter(b)).values()),
                         bpf_only=sum((Counter(b)-Counter(a)).values()))
    return result


def summarize(rows):
    v=sorted(rows)
    if not v:
        return None
    return dict(n=len(v),p50=v[(len(v)-1)//2],p95=v[math.ceil(.95*len(v))-1],maximum=v[-1])


def repetitions(sender,receiver,offset):
    """Match exact earlier byte ranges and the first subsequent DSACK block."""
    first={}
    result=[]
    for event in sender['events']:
        if not event['payload_B']:
            continue
        key=(event['seq'],event['end'])
        ns=event['ns']
        if event['repeated_B']:
            dsack=next((x['ns']-ns for x in receiver['events'] if x['ns']>=ns
                        and x['dsack'] and x['sack'][0]==list(key)),None)
            result.append(dict(seq=key[0],end=key[1],get_relative_ns=ns+offset,
                               overlap_B=event['repeated_B'],acked_before=event['already_acked'],
                               since_first_ns=ns-first[key] if key in first else None,
                               to_dsack_ns=dsack))
        first.setdefault(key,ns)
    return result


def reduce(root,evidence,nic):
    ns=json.loads((evidence/f'{nic}-namespace.json').read_bytes())
    closed=json.loads((evidence/f'{nic}-closure.json').read_bytes())
    require(ns['nic']==nic and ns['napi'] and not ns['napi_frags'] and ns['generic_receive_offload']
            and ns['mtu']==1500 and closed==dict(nic=nic,captures=4,state='complete'),'namespace')
    log=[json.loads(line) for line in (root/'log.jsonl').read_text().splitlines()]
    require(log[-1]['event']=='closed' and log[-1]['kernel']==KERNEL and
            log[-2]==dict(event='release',restored=True) and
            [r['slot'] for r in log if r['event']=='verified']==[1,2,3,4],'guest closure')
    sockets=tap(root/'tap.pcap')
    rows=[]
    for slot,(cap,one) in enumerate(PLAN,1):
        p=f'{slot:02}'
        pre=f'{nic}-{p}'
        edges=json.loads((root/(p+'-edges.json')).read_bytes())
        meta=json.loads((evidence/(pre+'.json')).read_bytes())
        require(edges['model']==MODELS[nic] and meta['nic']==nic and meta['slot']==slot
                and meta['ready']['hooks']==['napi_gro_receive_entry','net_dev_start_xmit'],'attachment')
        port=meta['stopped']['client_port']
        require(port and edges['cap_MiB']==cap and edges['qd1']==one and edges['sha256']==ZERO,'geometry')
        raw=(root/(p+'-trace.csv')).read_bytes()
        tree=(root/(p+'-read-tree.csv')).read_bytes()
        app=project(raw,tree,name=pre,cap=cap*MIB,window=cap*MIB if one else 0,digest=ZERO,
                    trace_sha256=sha256(raw).hexdigest(),tree_sha256=sha256(tree).hexdigest())
        t0=int(next(csv.DictReader(raw.decode().splitlines()))['start_ns'])
        pkt,timers=decode((evidence/(pre+'.bin')).read_bytes(),meta,port)
        require(not timers and edges['start']<=t0<t0+app['duration_ns']<=edges['end'],'client clock')
        frames=sockets.pop(port)
        agreement=compare(pkt,frames)
        require(all(v['same_order'] for v in agreement.values()),'capture mismatch')
        cli,srv=flow(pkt,[t0+t for t in app['sink']],block=None)
        a,b=edges['pre'],edges['post']
        x,y=mib(a),mib(b)
        counters={k:y[k]-x[k] if k in y and k in x else None for k in FIELDS}
        nic_delta={k:change(netstats(a,k),netstats(b,k)) for k in ('pc','guest')}
        sched=[change(a['qemu'][k],b['qemu'][k]) for k in a['qemu'].keys() & b['qemu'].keys()]
        offset=pkt[0]['ns']-t0
        data=[v for v in srv['events'] if v['payload_B']]
        require(srv['unique_B']>=49*MIB,'coverage')
        summary=[]
        order=sorted(range(1,len(app['recv'])+1),key=lambda j:app['recv'][j-1])
        observed=[v for v in data if 0<=v['ns']+offset<app['duration_ns']]
        intervals=[v['ns']-u['ns'] for u,v in zip(observed,observed[1:])]
        for i,(l,h) in enumerate(zip([0]+app['sink'],app['sink'])):
            burst=[v for v in data if l<=v['ns']+offset<h]
            summary.append(dict(index=i+1,gap_ns=h-l,seen_B=sum(v['payload_B'] for v in burst),
                                first_data_ns=burst[0]['ns']+offset-l if burst else None,
                                last_to_sink_ns=h-burst[-1]['ns']-offset if burst else None,
                                repeats=sum(v['repeated_B']>0 for v in burst)))
        rows.append(dict(nic=nic,slot=slot,cap_MiB=cap,qd1=one,max_depth=app['max_depth'],
                         MiB_s=app['mean_MiB_s'],gap_ns=max(s['gap_ns'] for s in summary),delivery=summary,
                         guest_features_available='ethtool: not found' not in a['features'],
                         fit_allowed=False,first_sink_ns=app['sink'][0],
                         max_between_ns=app['max_between_sinks_ns'],recv_order=order,
                         get_ns=app['duration_ns'],peak_B=app['peak_B'],
                         data_lengths=dict(Counter(v['payload_B'] for v in data)),
                         get_interarrival_ns=summarize(intervals),
                         get_gaps_over_1ms=sum(t>1000000 for t in intervals),
                         get_gaps_over_100ms=sum(t>100000000 for t in intervals),
                         submit_ns=app['submit'],recv_ns=app['recv'],sink_ns=app['sink'],
                         pair=agreement,delta=counters,netdev_delta=nic_delta,
                         qemu_cpu_ns=sum(t[0] for t in sched),qemu_wait_ns=sum(t[1] for t in sched),
                         ack_sacks=sum(bool(r['sack']) for r in cli['events']),dsacks=cli['dsack_packets'],
                         zero_window=sum(r['win_raw']==0 for r in cli['events']),
                         ack_delay_ns=summarize([r['to_ack_ns'] for r in data if r['to_ack_ns'] is not None]),
                         client_ranges=repetitions(cli,srv,offset),guest_ranges=repetitions(srv,cli,offset),
                         client_repeat_B=cli['repeated_B'],guest_dsacks=srv['dsack_packets'],
                         client_repeats=cli['overlap_packets'],
                         client_ack_events=sum(bool(r['flags'] & 16) for r in cli['events']),
                         gap_close_ns=summarize([r['all_gaps_closed_ns'] for r in data if 'all_gaps_closed_ns' in r]),
                         open_gap=srv['open_gap'],data_events=len(data),multi_gso=sum(v['gso']>1 for v in data),
                         interarrival_ns=summarize([v['ns']-u['ns'] for u,v in zip(data,data[1:])]),
                         repeats=srv['overlap_packets'],repeated_B=srv['repeated_B'],unique_B=srv['unique_B']))
    require(not sockets,'unexpected SMB socket')
    return rows


if __name__=='__main__':
    print(json.dumps(reduce(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]),indent=2,sort_keys=True))
