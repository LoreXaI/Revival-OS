"""Read the private archive into a new directory, without contacting the server."""
import os,json,hashlib,sys
from pathlib import Path
w=Path(sys.argv[1])
w.mkdir()
(w/'input').mkdir()
archive=Path(os.environ['R'])/'out/lab-results/opt-01'
k=Path(os.environ['W'])/'kirkwood-sim/wiki/docs/testing/evidence/eth06'
x=Path(os.environ['X'])/'tools/opt-01/c'
a=archive/'a/service'
manifest={}
def raw(name,f,proj=None):
    b=f.read_bytes()
    manifest[name]=hashlib.sha256(b).hexdigest()
    if proj:b=(json.dumps(proj(json.loads(b)),indent=2)+'\n').encode()
    (w/'input'/name).write_bytes(b)
raw('tx.txt',x/'s1physical/samples/tx.txt')
raw('b1.json',archive/'c/pipeline92/b1.json')
raw('ordinary.json',k/'physical-94-v1/extras.json',lambda d:d['rows'][3:])
raw('guest.json',x/'smb/data.json',lambda d:[{n:r[n] for n in ('duration_ns','cap_KiB','mode','reads')} for r in d['runs']])
raw('service.json',a/'metrics.json',lambda d:d['samples'])
raw('history.json',a/'history-v2.json')
b=archive/'b/smb96/opt01-smb96-ram-01'
def pinned(path,pin):
    blob=path.read_bytes()
    if hashlib.sha256(blob).hexdigest()!=pin:raise ValueError(path)
    return json.loads(blob)
mpin='0ee9edb94150db782ad5828d2cbc9c6846c6d94de8ee0e727cf9a57ad8277291'
ledger=pinned(b/'manifest.json',mpin)
cols='snd_wnd snd_cwnd snd_mss notsent_bytes unacked busy_time sndbuf_limited rwnd_limited total_retrans'.split()
edges=[]
for i,row in enumerate(json.loads((w/'input/service.json').read_text()),1):
    f=b/f"{b.name}-{i:02d}-{row['v'].lower()}"
    assert ledger[f.name+'/manifest.json']==row['seal']
    inner=pinned(f/'manifest.json',row['seal'])
    name='endpoint-pair.json'
    fp=inner[name]
    assert fp==ledger[f.name+'/'+name]
    vals=pinned(f/name,fp)['rows']
    edges.append(dict(profile=row['v'],seal=row['seal'],pair=fp,nas=[{k:t['nas']['tcp'][k] for k in cols} for t in vals]))
(w/'input/tcp.json').write_text(json.dumps(edges,indent=2)+'\n')
manifest['tcp.json']=mpin
(w/'parents.json').write_text(json.dumps(manifest,indent=2)+'\n')
