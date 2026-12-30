"""Read-only GE1 receiver frame pair. NAS-wide mixed windows, no rate inference."""
from pathlib import Path
import re

import frames as _f

MAC = 'rx_bytes rx_packets rx_errors rx_dropped rx_missed_errors tx_bytes tx_packets tx_errors tx_dropped'.split()
SOFT = ('NET_RX','NET_TX','TIMER','SCHED')


def _edge(lines,side):
    _f.require(len(lines)>2,'incomplete frame')
    head,last=lines[0].split(),lines[-1].split()
    _f.require(len(head)==len(last)==5 and head[:2]==['FRAME',side]
               and last[:4]==['END_FRAME',*head[1:4]]
               and head[2].isdigit() and head[3].isdigit(),'frame binding')
    def stamp(s):
        _f.require(bool(re.fullmatch(r'[0-9]+\.[0-9]{2}',s)),'uptime')
        return int(s.replace('.',''))
    times=[stamp(head[4]),stamp(last[4])]
    _f.require(times[0]<=times[1],'frame time')
    norm=[]
    sn=[]
    udp=[]
    tags=set()
    for line in lines[1:-1]:
        fields=line.split()
        _f.require(len(fields)>=2 and fields[0] not in ('FRAME','END_FRAME'),'nested frame')
        k=fields[0]
        if k=='softnet':
            sn=list(map(lambda s:int(s,16),fields[1:]))
            _f.require(len(sn)>=3,'softnet fields')
            line=' '.join(fields[:4])
        elif k=='ge1':
            _f.require(len(fields)==3 and fields[1] in MAC,'mac counter')
            line='ge0 '+' '.join(fields[1:])
        elif k=='irq':
            _f.require(len(fields)>=3 and fields[1].rstrip(':').isdigit() and fields[2].isdigit(),'irq')
            line=' '.join(fields[:3])
        elif k=='softirq':
            if fields[1].rstrip(':') not in SOFT:
                continue
            _f.require(len(fields)==3 and fields[2].isdigit(),'softirq')
        elif k=='Udp:':
            udp.append(fields[1:])
            continue
        elif k not in ('cpu','mem_available_kib','Tcp:','TcpExt:'):
            continue
        if k not in ('Tcp:','TcpExt:'):
            tag=(k,fields[1].rstrip(':') if k in ('ge1','softirq','irq') else None)
            _f.require(tag not in tags,'duplicate counter')
            tags.add(tag)
        norm.append(line)
    x=_f.split(norm)
    if len(udp)==2:
        x['Udp']=dict(zip(udp[0],map(int,udp[1]),strict=True))
    if len(sn) in (13,15):
        _f.require(sn[12]==0,'softnet CPU index')
        x['softnet'].update(received_rps=sn[9],flow_limit=sn[10])
        x['backlog']=dict(total=sn[11])
        if len(sn)==15:
            x['backlog'].update(input=sn[13],process=sn[14])
    x['ge1']=x.pop('ge0',{})
    return tuple(map(int,head[2:4])),times,x


def _reduce(before,after):
    i,ta,a=_edge(before,'before')
    j,tb,b=_edge(after,'after')
    _f.require(i==j and ta[1]<=tb[0],'different arm, cap or time')
    out=dict(index=i[0],cap=i[1],frame_ms=(tb[0]-ta[0])*10,
             envelope_ms=[(tb[0]-ta[1])*10,(tb[1]-ta[0])*10],
             mem_kib=[x.get('mem_available_kib') for x in (a,b)],
             backlog_edges=[x.get('backlog') for x in (a,b)])
    out['missing']=[]
    try:
        out.update(_f.cpu(a['cpu'],b['cpu']))
        # cpu() normalizes by a 256 MiB dose. These two files alone cannot prove delivery.
        out.pop('frame_ms_MiB',None)
        out['cpu_ticks']=[y-x for x,y in zip(a['cpu'],b['cpu'],strict=True)]
    except (KeyError,ValueError):
        out['missing'].append('cpu')
    for k in ('ge1','softnet','irq','softirq','Tcp','TcpExt','Udp'):
        left,right=a.get(k,{}),b.get(k,{})
        values=_f.delta(left,right)
        if k=='Tcp':
            for key in ('RtoAlgorithm','RtoMin','RtoMax','MaxConn','CurrEstab'):
                values.pop(key,None)
                left.pop(key,None)
                right.pop(key,None)
        if not values:
            out['missing'].append(k)
        wanted=set(MAC if k=='ge1' else SOFT if k=='softirq' else [])
        out['missing'].extend(k+'.'+name for name in sorted((set(left)|set(right)|wanted)-values.keys()))
        out[k]=values
    if None in out['backlog_edges']:
        out['missing'].append('backlog_edges')
    if None in out['mem_kib']:
        out['missing'].append('mem_kib')
    return out


def frame(before: Path,after: Path)->dict:
    return _reduce(*(Path(p).read_text(encoding='ascii').splitlines() for p in (before,after)))


def _test():
    def synth(phase,n):
        return f'''FRAME {phase} 1 128 {10+n}.01
cpu {20+n} 0 2 {10+n} 0 0 0 0
mem_available_kib {9000-n}
softirq NET_RX: {10+n}
softirq NET_TX: 6
softnet {31+n:x} 0 0 0 0 0 0 0 0 a 0 {3-n} 0 1 {2-n}
irq 11: {87+n} chip eth1
Tcp: CurrEstab RetransSegs
Tcp: 1 {n}
TcpExt: TCPBacklogDrop
TcpExt: {3+n}
ge1 rx_dropped {5+n}
ge1 rx_errors unavailable
END_FRAME {phase} 1 128 {10+n}.03'''.splitlines()
    a,b=synth('before',0),synth('after',1)
    r=_reduce(a,b)
    assert r['busy_ticks']==1 and r['frame_ticks']==2 and r['softnet']['processed']==1
    assert r['Tcp']=={'RetransSegs':1} and r['TcpExt']['TCPBacklogDrop']==1
    assert r['ge1']=={'rx_dropped':1} and r['irq']=={'11':1} and 'softirq.TIMER' in r['missing']
    assert r['backlog_edges'][1]['total']==2 and r['mem_kib']==[9000,8999]
    a.insert(3,'softirq TIMER: 10');b.insert(3,'softirq TIMER: 12')
    assert _reduce(a,b)['softirq']['TIMER']==2
    for bad in [b[:-1],[s.replace(' 128 ',' 256 ') for s in b],b[:3]+b[2:]]:
        try: _reduce(a,bad)
        except ValueError: pass
        else: raise AssertionError('invalid frame accepted')
    print('GE1 frame synthetic PASS')


if __name__=='__main__':
    _test()
