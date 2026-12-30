"""Offline diagnostic summaries. No endpoints or interpolation across arms."""
from transport import segments
from replay import cpu,require,parse,contrasts,NET,RAM
import json
from pathlib import Path
from collections import defaultdict
import sys

def split(lines):
    buckets=defaultdict(list)
    for row in lines:
        k,*rest=row.split()
        buckets[k].append(rest)
    out={}
    for k,v in buckets.items():
        try:
            if k in ('cpu','mem_available_kib','softnet','uptime'):
                assert len(v)==1
                if k=='cpu': out[k]=list(map(int,v[0]))
                elif k=='mem_available_kib': out[k]=int(v[0][0])
                elif k=='uptime': out[k]=round(float(v[0][0])*100)
                else: out[k]=dict(zip(('processed','drop','squeeze'),[int(n,16) for n in v[0]],strict=True))
            elif k in ('Tcp:','TcpExt:'):
                assert len(v)==2
                out[k[:-1]]=dict(zip(v[0],map(int,v[1]),strict=True))
            elif k in ('softirq','ge0','irq'):
                out[k]={r[0].strip(':'):int(r[1]) for r in v if r[1].isdigit()}
                if len(out[k])!=len(v) and k!='ge0': del out[k]
        except (ValueError,TypeError,IndexError,AssertionError):
            out.pop(k,None)
    return out

def delta(a,b):
    return {k:b[k]-a[k] for k in sorted(a.keys()&b.keys()) if b[k]>=a[k]}

def frame(f):
    a,b=map(split,(f['before'],f['after']))
    result={}
    if 'cpu' in a and 'cpu' in b:
        try: result.update(cpu(a['cpu'],b['cpu']))
        except ValueError: pass
    for k in ('Tcp','TcpExt','ge0','softnet','softirq','irq'):
        if k in a and k in b: result[k]=delta(a[k],b[k])
    if 'uptime' in a and 'uptime' in b:
        result['frame_ms']=(b['uptime']-a['uptime'])*10
    result['mem_kib']=[v.get('mem_available_kib') for v in (a,b)]
    return result

def peer(tx):
    ts=tx['blocks_done_ns']
    require(tx['bytes_enqueued']==2**28 and len(ts)==4096 and ts==sorted(ts) and ts[-1]<=tx['half_close_ns'],'sender')
    gaps=sorted(t-s for t,s in zip(ts[1:],ts))
    a=tx['tcp_info_before']
    b=tx['tcp_info_after_receiver']
    stats={'enqueue_ms':(ts[-1]-tx['begin_ns'])/1e6,
           'gap_ms':{str(k):gaps[(4095*k-1)//100]/1e6 for k in (50,95,99,100)}}
    if a and b and a['status']==b['status']=='ok':
        values=delta(a['fields'],b['fields'])
        stats['tcp']={k:values[k] for k in ('total_retrans','bytes_retrans','bytes_sent','bytes_acked','data_segs_out') if k in values}
    return stats

def all_rows(folder,tail=None):
    result=[]
    for i,mode in enumerate(RAM+NET,1):
        prefix=(tail if tail and i>=11 else folder)/f'{i:02}-{mode}'
        get=lambda kind:prefix.with_suffix('.'+kind+'.json')
        if not get('rx').exists(): break
        r=parse(json.loads(get('rx').read_bytes()),mode)
        if get('counters').exists(): r['frame']=frame(json.loads(get('counters').read_bytes()))
        if get('tx').exists():
            tx=json.loads(get('tx').read_bytes())
            r['sender']=peer(tx)
            rx=json.loads(get('nas-tcp').read_bytes()) if get('nas-tcp').exists() else {}
            r['tcp']=segments(tx,rx)
        result.append(r)
    return result

if __name__=='__main__':
    rows=all_rows(Path(sys.argv[1]))
    print(json.dumps(dict(rows=rows,process_delta_ms_MiB=contrasts(rows) if len(rows)==12 else None),indent=2,sort_keys=True))
