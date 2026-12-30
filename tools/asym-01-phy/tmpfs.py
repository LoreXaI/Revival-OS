"""Offline digest and invariant replay. No boot and no writes."""
from hashlib import sha256
from pathlib import Path
import json
import re

import sys
base = Path(sys.argv[1]) if __name__ == "__main__" else None
def check(ok, label):
    if not ok:
        raise ValueError(label)
def digest(path):
    return sha256((base/path).read_bytes()).hexdigest()
def load(path):
    return json.loads((base/path).read_bytes())

def reduce_console(log):
    rows = [r for r in log.splitlines() if r]
    def series(tag):
        return [r[len(tag)+1:] for r in rows if r.startswith(tag+' ')]
    def ints(tag):
        return [list(map(int,x.split())) for x in series(tag)]
    markers=['IDENTITY LDMIA-U','MODULES-READY','BASE 32768','ARM 2 3 256',
             'GATE OK','MODES-RESTORED','RETURN 32768','VETO-BUSY',
             'RETURN 32768','RAM-CLOSED','VERIFIED LDMIA-U services raid1 2 1.0',
             'FINISH rc=0','reboot: Power off not available: System halted instead']
    check([x for x in rows if x in markers]==markers,'boot/return')
    check(not re.search('BUG:|WARNING: CPU:|Kernel panic|Oops:|Call trace:',log),'warning')
    check(series('OP')==['fs -1 28 -2 0 0 0 0 0','reset 0 0 -2 0 0 0 0 0',
                         'odd 65539 0 -2 0 0 0 0 0','reset 0 0 -2 0 0 0 0 0'],'syscalls')
    sn=[r.split() for r in series('SNAP')]
    check([x[0] for x in sn]==list('PLMWZ') and len({x[1] for x in sn})==1,'same inode')
    check([list(map(int,x[2:])) for x in sn]==[[131072,256,57,57,0]]+
          [[0,0,-1,-1,0]]*2+[[65540,136,0,113,0]]*2,'contents')
    check(series('PROBE')==['prepare 33554569 OK','send 262181 OK']+
          ['verify 262181 OK']*3,'aligned verification')
    counters=series('STAT23')
    check([x.split()[0] for x in counters]==['before','partial','odd','aligned'],'stage')
    c=[list(map(int,s.split()[1:])) for s in counters]
    check(c==[[0]*5]+[[128,32,32,2,0]]*2+[[192,96,32,2,0]],'donations')
    rpc=ints('WRPC')
    check(rpc==[[3,3,0,524684],[1,1,0,65672],[2,2,0,262448]],'RPC')
    nfsd=ints('NFSD')
    check(nfsd==[[0,262144],[0,327683],[0,589864]],'NFSD')
    phases=[]
    for i,name in enumerate(('enospc','offset1','aligned')):
        phases.append(dict(phase=name,write_rpc=rpc[i][0],transmissions=rpc[i][1],
            timeouts=rpc[i][2],write_sent_B=rpc[i][3],server_write_counter_B=nfsd[i][1],
            page_deltas=dict(zip(('eligible','ok','cache','error','noslot'),
                                 (n-p for p,n in zip(c[i],c[i+1]))))))
    return dict(profile='ARM926 loopback NFSv3 TCP AUTH_SYS sync N256 two workers tmpfs 48 MiB',
        boots=1,rx_align=2,rxpage=3,write_errno=28,fsync_after_error=0,close_after_error=0,
        local_prefix_B=131072,remote_reset_same_inode=True,offset1_B=65539,first_byte_after_sync=0,
        aligned_B=262181,integral_checks=3,return_verified=True,phases=phases)

def replay():
    check(digest('run/end.json')=='6fd4cd03013849e9811196a16fe54cc8f5170b0d93d88c232918a801e29a62a5','receipt')
    receipt=load('run/end.json')
    for f in ('start.json','console'):
        check(digest('run/'+f)==receipt[f],f)
    start=load('run/start.json')
    check(start['tag']=='LDMIA-U' and start['case']==['raid1',2,'1.0'],'array')
    check(start['boot']['kernel']==digest('d16/native'),'kernel')
    for f in ('sunrpc','grace','lockd','nfsd','nfs','nfsv3'):
        check(start['kit'][f+'.ko']==digest('d16/'+f+'.ko'),f)
    check(start['kit']['services.sh']==digest('services.sh'),'script')
    result=reduce_console((base/'run/console').read_text())
    result.update(receipt=receipt,kernel_sha256=start['boot']['kernel'])
    return result
if __name__=='__main__':
    print(json.dumps(replay(),sort_keys=True,indent=2))
