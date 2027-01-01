"""Reconcile each synthetic kernel, boot seal, read dose and VM/network edges."""
import hashlib
import json
from pathlib import Path
import runpy
import sys
import types

here = Path(__file__).resolve().parent
old = here.parent/'raid1-read-03'
sys.path.insert(0,str(old))
ref = runpy.run_path(str(old/'reduce.py'))
need=ref['need']
K1='ee797346b094dcea7b430d83e831f6f4032c52b6d352f9f48c2d38901157458a'
K2='27dcaf4a6a6aa304f57874aa7a66bd39343c51808dc476ca3e9b8c05037ee86d'

K3='4a3c5be50fd475ff400369a784c4144b2ecdd722cbbb327362133a8c9912fddb'
AUTO='39ab99944a891b5e0f7c2b7be9804cbc2885531ddaec4c38bc56f67779743771'

K5='e0160017769d87e8d2d69b881e396cce9b93a428eb7dfb9011d8673dd8c5dbe2'
K4='c2e8b271f0efb16e944ecf36d35632bc241fb75ac165187988078a4fa3cfa6f8'
SMALL='91c541131c828afb56557128a4a8a256637504bc3cd359882fb665c762f7828e'

def reduce(folder):
    run=folder/'run'
    kernel=json.loads((run/'start.json').read_text())['boot']['kernel']
    need(kernel in (K1,K2,K3,AUTO,K4,K5,SMALL))
    def extended(label,text):
        # The pilot counted only sync and unexpected inside breaks.
        # Keep raw counters; reconcile only in the legacy assertion below.
        saved=[]
        clean=[]
        for line in text:
            w=line.split()
            if kernel==K1 and w[0]=='RA' and int(w[3])>=5:
                saved.append(int(w[7]))
                w[7]=str(int(w[7])+int(w[20]))
                line=' '.join(w)
            clean.append(line)
        if kernel in (AUTO,SMALL):
            auto=ref['rows'](text,'AUTOMATIC ')
            need(auto==[[0,128],[1,128]] and 'PASS-AUTO two files reopen no controller' in text)
            return dict(service='local',observed_pages=auto,tail=ref['rows'](text,'TAIL '))
        o=ref['dose'](label,clean)
        if 'final' in o and saved:
            o['final']['breaks']=saved[-1]
        if 'states' in o:
            o['states']=[r for r in ref['rows'](text,'RA ') if r[0]]
        o['vm']={}
        for name in ('nr_free_pages','nr_inactive_file','nr_active_file','nr_dirty',
                     'nr_writeback','workingset_refault_file','allocstall_normal',
                     'allocstall_movable','pgscan_kswapd','pgscan_direct','oom_kill',
                     'NET_TX:','NET_RX:'):
            a,b=ref['rows'](text,name+' ')
            o['vm'][name]=[a[0],b[0]]
        tcp=[r.split()[1:] for r in text if r.startswith('Tcp:')]
        need(len(tcp)==4 and tcp[0]==tcp[2])
        o['tcp_delta']={k:int(y)-int(x) for k,x,y in zip(tcp[0],tcp[1],tcp[3],strict=True)
                        if k in ('InSegs','OutSegs','RetransSegs','InErrs')}
        if ref['rows'](text,'HOT '):
            o['hot_kib_resident_pages']=ref['rows'](text,'HOT ')
        return o
    fn=ref['reduce']
    o=types.FunctionType(fn.__code__,dict(fn.__globals__,KERNEL=kernel,dose=extended))(folder)
    if folder.name in ('confirm','qualify'):
        need('PASS-KEEPER' in (run/'console').read_text())
        o['keeper']=hashlib.sha256((folder/'hold').read_bytes()).hexdigest()
    o.pop('vmstat')
    return o

if __name__=='__main__':
    data={Path(f).name:reduce(Path(f)) for f in sys.argv[1:]}
    need(len(data)==len(sys.argv)-1 and len(data)>0)
    print(json.dumps(dict(runs=data,words=ref['WORDS'],scope='ARM926 loopback ext4 MD1, includes verification, foreground fixture',
          units='KiB; pages 4096 B; read_merge_sector by device (512 B sectors); time_us; ticks HZ100; vm before/after; NET_TX/RX softirq counts; tcp_delta segments; grant sizes nominal only'),indent=2))
