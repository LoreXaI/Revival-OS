"""Private archive reader, only passive local inputs. No network."""
import hashlib,json,os,sys,subprocess
from pathlib import Path
w=Path(__file__).resolve().parent
r=Path(os.environ['R'])
k=r/'out/worktrees/kirkwood-sim'
e=k/'wiki/docs/testing/evidence'
sys.path.insert(0,str(k/'tools/kirkwood-sim/qk01'))
from eth06.sustained.review84 import physical
from mem02.cost import unpack
from ram.evidence import reduce
from ram.sustain import plan
root=r/'out/lab-results/opt-01/b/smb96/opt01-smb96-ram-01'
s=w.parent/'s1pipe'
pins={}
def read(path,sha=None):
    raw=path.read_bytes()
    sig=hashlib.sha256(raw).hexdigest()
    if sha and sig!=sha: raise ValueError(path)
    if path.is_relative_to(e):
        orig=subprocess.check_output(['git','-C',k,'show','c18f8df:'+str(path.relative_to(k))])
        if orig!=raw:raise ValueError('historical drift')
    pins['tools/opt-01/c/s1pipe/'+str(path.relative_to(s)) if path.is_relative_to(s) else str(path.relative_to(r))]=sig
    return json.loads(raw)
result=read(s/'result.json','67389dff80e476681d46167989d17bf03f00298a875ccbd11353980b910c518f')
m=read(root/'manifest.json','0ee9edb94150db782ad5828d2cbc9c6846c6d94de8ee0e727cf9a57ad8277291')
service=read(s/'input/service.json')
for i,(a,b) in enumerate(zip(service,result['service'],strict=True),1):
    f=root/f"{root.name}-{i:02d}-{a['v'].lower()}"
    assert m[f.name+'/manifest.json']==a['seal']==b['seal']
    inner=read(f/'manifest.json',a['seal'])
    name='endpoint-pair.json'
    assert m[f.name+'/'+name]==inner[name]
    x,y=[t['nas'] for t in read(f/name,inner[name])['rows']]
    a['global_ticks']=[j-i for i,j in zip(x['system']['ticks'],y['system']['ticks'],strict=True)]
    a['tcp_delta']={k:y['tcp'][k]-x['tcp'][k] for k in ('data_segs_out','data_segs_in','bytes_acked','bytes_retrans','total_retrans','busy_time','sndbuf_limited','rwnd_limited')}
    a['hidden_ns']=round(b['model']['2']['hidden_ms_MiB']*49e6)
eth=read(e/'eth06/turn84-v1/plateau-84a.json')
groups=physical(eth,256)
layout=[{k:v for k,v in c.items() if isinstance(v,(str,int))} for c in read(e/'eth06/s1-87-v1/layouts.json')['cases'] if c['size_MiB']==49 and c['mode']=='direct' and c['read_KiB'] in (1024,8192) and c['batch_B']==122880]
net=read(e/'qk01/mem-v1/net.json')['rows']
net24=read(e/'qk01/mem-v1/net24.json')['rows']
lines=unpack(read(e/'qk01/mem-v1/lines.json'))
su=read(e/'qk01/bus-v1/sustain.json')
copy=next(c for c in reduce(su)['cells'] if c['operation']=='copy')
def direct(rows):
    return [{k:z[k] for k in ['variant','payload_B','blocks_mod64','wall_ns','cpu_ns','gather_B','verified']} for z in rows if z['variant'] in ('direct','stock') and z['stage'] in ('full','residue')]
data=dict(parents=pins,service=service,isolated=result['physical_isolated'],layout=layout,
          eth=[{k:z[k] for k in ('id','role','port','time','size_B','nas_ticks','tick_span_ns')}|dict(cpu_ns=z[z['role']]['cpu_ns'],retx=z['tx']['tcp']['total_retrans']) for z in eth['rows']],
          groups=groups,net=direct(net),net24=direct(net24),
          copy_4K=[{k:z[k] for k in ('operation','cpu_ns','logical_B')} for z in lines if z['size_B']==4096 and z['src_offset']==z['dst_offset']==0],
          copy_sustained=copy,sustain_samples=[a[1:3] for a,b in zip(su['samples'],plan()['steps'],strict=True) if b['operation']=='copy'])
print(json.dumps(data,sort_keys=True,indent=2))
