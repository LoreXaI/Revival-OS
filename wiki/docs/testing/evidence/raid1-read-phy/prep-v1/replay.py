"""Offline cross-checks of the physical BBL summary and the ARM926 exit markers."""
from pathlib import Path
import copy
import json
import re

def require(test, name):
    if not test:
        raise ValueError(name)

def verify(row):
    require(row['schema']=='read-phy-prep-1','schema')
    b=row['bbl']
    require(not b['errors'] and not b['any_populated'] and b['classification']=='assente','BBL')
    require(row['data_offset_sectors']==[0,0],'offset')
    require([m['role'] for m in b['members']]==['rd0','rd1'],'roles')
    for m in b['members']:
        g=m['geometry']
        size,unit=g['Array Size'].split()
        avail,sector=g['Avail Dev Size'].split()
        sup,sunit=g['Super Offset'].split()
        require((unit,sector,sunit)==('KiB','sectors','sectors'),'units')
        require(g['Unused Space']=='before=0 sectors, after=256 sectors' and
                0<int(size)*2==int(avail)==int(sup)-256,'size')
        require(m['clean'] and m['mdadm_no_list'] and m['feature']==m['entries_capacity']==0
                and not m['errors'] and m['classification']==m['metadata_hint']==
                m['examine_badblocks_hint']=='assente','mdadm')
        require(m['sysfs_bytes']==[0,0] and m['sysfs']['state']==['in_sync'] and
                all(m['sysfs'][k]==dict(records=0,sectors=0)
                    for k in ('bad_blocks','unacknowledged_bad_blocks')),'sysfs')
    require(b['members'][0]['geometry']==b['members'][1]['geometry'],'pair')
    f=row['fixture']
    require(f['size']==5*1024**3<=512*f['blocks_512'] and f['extents']==12 and
            f['sha256']=='add9adf6c2baff0920392e8e8169d4ba46fce6f1604b9936cdaa1e9d29a56d19','fixture')
    require(row['independent_object_post'] and row['md_state']==['active','clean'],'stable post')
    log=row['guest_events']
    pos=0
    for name,caps in [('aa',[128,128]),('normal',[128,512,1024,1024,512,128]),
                      ('eof',[128]),('expiry',[128]),('fault',[128])]:
        stop=len(caps)==1
        i=log.index('KEEPER-EXIT '+name+(' 3' if stop else ' 0'),pos)
        pos=log.index('PASS-keeper-'+name,i)
        part=log[i:pos]
        require([s.split()[2:] for s in part if s.startswith('DRAINED ')]==
                [[str(j),str(k)] for j,k in enumerate(caps,1)],'drained')
        require(part[-2].startswith('RESTORED ') and part[-2].endswith(' 0 128')
                and part[-1].startswith('FINAL_STOPPED ' if stop else 'FINAL_OK '),'restore')
        if stop:
            require(part.index('RA-APPLIED 512')<part.index('RA-RETURNED 128'),'failure path')
    require(log[-3:]==['PASS-late-veto','PASS-RAID-FIXTURE','FINISH rc=0'],'guest')
    require(all(re.fullmatch('[0-9a-f]{64}',s) for s in row['private_sha256'].values()),'digest')

if __name__=='__main__':
    data=json.loads(Path(__file__).with_name('observed.json').read_text())
    verify(data)
    for path,bad in [(('bbl','members',1,'feature'),8),(('data_offset_sectors',0),1),
                     (('bbl','members',0,'sysfs_bytes',0),1),(('fixture','size'),2**32),
                     (('md_state',1),'active'),(('guest_events',-1),'FINISH rc=1')]:
        x=copy.deepcopy(data)
        obj=x
        for key in path[:-1]:
            obj=obj[key]
        obj[path[-1]]=bad
        try:
            verify(x)
        except ValueError:
            continue
        raise RuntimeError(path)
    print('BBL assente su entrambi, file 5 GiB, rientri ARM926 e sei controlli negativi verificati')
