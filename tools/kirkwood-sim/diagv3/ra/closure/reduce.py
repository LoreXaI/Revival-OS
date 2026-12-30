"""Private full consoles to public, typed observations. No guest or network."""
from hashlib import sha256
from pathlib import Path
import json
import re
import sys

if __package__:
    from .verify_ra_inputs import PINS
else:
    from verify_ra_inputs import PINS

NFS = ('nfs','reverse','ordinary')
RUNS = (*NFS,'local','eio','pressure')
FIELDS = {
    'RA': 'mode hits grant first breaks conflicts other',
    'NFSD': 'stage mode end_mib pages',
    'CONFLICT':'latched frozen',
    'ADVICE':'sequential_mib random_mib normal_mib willneed_mib grants',
    'DUAL':'first_mib second_mib rounds other grants',
    'PRESSURE':'anon_mib avail_kib grants',
    'INTERRUPT':'sigkill ref_mib rearm_mib',
    'EIO':'acknowledged errno sector before_pages reset_grants',
}

def check(ok,why):
    if not ok:
        raise ValueError(why)

def rows(lines,key):
    fields=FIELDS[key].split()
    pattern=key+''.join(r' '+k+r'=(\d+)' for k in fields)
    return [dict(zip(fields,map(int,m.groups()))) for s in lines if (m:=re.fullmatch(pattern,s))]

def pairs(lines,keys,sep):
    result={}
    for name in keys:
        v=[int(x) for x in re.findall('^'+name+sep+r'\s*(\d+)$','\n'.join(lines),re.M)]
        check(len(v)==2 and v[1]>=v[0],name)
        result[name]=v
    return result

def one(base,kind):
    raw=(base/'console').read_bytes()
    log=base.with_suffix('.log').read_bytes()
    lines=raw.decode(errors='replace').splitlines()
    check(lines.count('PASS-RA')==1 and lines.count('REVIVAL_SERVICE_RC_0')==3 and
          b'System halted instead' in raw and 'mdadm: stopped /dev/md0' in lines,'return')
    for s in (b'FAIL line',b'Kernel panic',b'Oops:',b'WARNING: CPU:',b'BUG:',b'Out of memory:'):
        check(s not in raw,'guest fault')
    pins=dict(re.findall(r'^(\S+) ([0-9a-f]{64})$',log.decode(),re.M))
    fixture=pins.pop('fixture')
    check(pins==PINS,'input pins')
    states=rows(lines,'RA')
    check(states and all(s['conflicts']==0 for s in states),'unexpected conflict')
    out=dict(console_sha256=sha256(raw).hexdigest(),log_sha256=sha256(log).hexdigest(),
             fixture_sha256=fixture,states=states,
             sources={name:sha256((base/'kit'/name).read_bytes()).hexdigest()
                      for name in ('fixture.c','guest.py','guest.sh')})
    if kind in NFS:
        mount,=[x for x in lines if ' /tmp/nfs-read nfs ro,' in x]
        check('vers=3,rsize=262144,' in mount and 'proto=tcp,' in mount and 'OK capnfs' in lines,'mount')
        restored,=[int(x.split()[1]) for x in lines if re.fullmatch(r'RESTORED \d+',x)]
        read,=[list(map(int,x.split()[1:])) for x in lines if x.strip().startswith('READ:')]
        cache=pairs(lines,('cache hits','acquisitions','allocations','releases'),':')
        stages=rows(lines,'NFSD')
        check(len(stages)==5 and len(states)==6,'stages')
        if kind=='nfs':
            check(stages[-1]['end_mib']==40,'EOF')
            stages[-1]['pages']=None  # the fixture prints a sentinel at EOF
        out.update(client_advice='default' if kind=='ordinary' else 'RANDOM',rsize=262144,
                   transport='NFSv3 TCP loopback',read_mib=40,stages=stages,filecache=cache,
                   rpc_read=read[0],rpc_transmissions=read[1],rpc_major_timeouts=read[2],
                   rpc_errors=read[8],restored_block_bytes=restored)
    else:
        entries={'local':['CONFLICT','ADVICE','DUAL','PRESSURE','INTERRUPT'],
                 'eio':['EIO'],'pressure':['PRESSURE']}[kind]
        for key in entries:
            row,=rows(lines,key)
            out[key.lower()]=row
        if kind=='local':
            check(all('OK '+m in lines for m in ['conflict','advice','concurrent','pressure','interrupt']),'local')
            value,=re.findall(r'^RESIDENT after_MiB=24 pages=(\d+)$','\n'.join(lines),re.M)
            out['interrupt']['pages_after_ref']=int(value)
        if kind=='pressure':
            out['vmstat']=pairs(lines,('pgscan_kswapd','pgsteal_kswapd','pgscan_direct',
                                       'pgsteal_direct','oom_kill','workingset_refault_file'),' ')
    return out

def validate(runs):
    for kind in NFS:
        row=runs[kind]
        states=row['states']
        modes=[0,256,128,2,0] if kind=='reverse' else [0,128,256,2,0]
        check([s['mode'] for s in states]==[0]+modes,'mode readback')
        check([s['mode'] for s in row['stages']]==modes,'order')
        check(all(a['hits']<b['hits'] for a,b in zip(states[1:4],states[2:5])),'no live cap')
        check(row['rpc_errors']==row['rpc_major_timeouts']==0,'RPC')
        cache=row['filecache']
        check(cache['releases']==[0,0] and cache['allocations']==[0,1] and
              cache['acquisitions']==[0,row['rpc_read']] and
              cache['cache hits']==[0,row['rpc_read']-1],'NFSD filecache')
    local=runs['local']
    check(local['conflict']['latched']==1 and local['conflict']['frozen']>0,'BDI')
    check(local['advice']['grants']>0 and local['states'][4]['grant']==local['states'][5]['grant']==0,'advice')
    check(local['dual']['other']>0 and local['dual']['grants']>0,'second reader')
    check(local['interrupt']['sigkill']==1 and local['interrupt']['pages_after_ref']<=64,'interrupt')
    eio=runs['eio']
    check(eio['eio']['acknowledged']==2 and eio['eio']['errno']==5 and
          eio['states'][2]['grant']==0 and eio['eio']['reset_grants']>0,'EIO')
    vm=runs['pressure']['vmstat']
    check(runs['pressure']['pressure']['anon_mib']==92 and local['pressure']['anon_mib']==76,'pressure')
    check(vm['oom_kill']==[0,0] and vm['pgscan_kswapd'][1]>vm['pgscan_kswapd'][0],'reclaim')

def reduce(folder):
    runs={kind:one(folder/(kind+'1'),kind) for kind in RUNS}
    validate(runs)
    return dict(schema=1,source='ARM926 VersatilePB QEMU, isolated',pins=PINS,
                ram_mib=128,md_metadata='1.0',members=2,page_bytes=4096,
                file_mib=40,physical=False,fit_allowed=False,runs=runs)

if __name__=='__main__':
    print(json.dumps(reduce(Path(sys.argv[1])),indent=2,sort_keys=True))
