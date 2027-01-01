"""Offline diagnostic sidecar. Never infer last grant from the sum or from first."""
from pathlib import Path
import hashlib
import json
import sys
from .reducer import MIB, OFFSET, unpack, status
from .unified import keeper
from diagv3.timing import check


def intervals(rows, timed=True):
    check(len(rows)>=2, 'missing edges')
    last=None
    windows=[]
    for stamp,progress,raw in rows:
        state=unpack(raw)
        check(state['mode']==3 and not state['conflicts'] and not state['other'],'attribution')
        check(type(progress) is int and progress>=0,'progress')
        check((not timed and stamp is None) or (timed and type(stamp) is int and 0<stamp<2**64),'stamp')
        if last is None:
            check(progress==0 and state['hits']==0,'arm')
        else:
            t,p,s=last
            check(progress>=p and (not timed or stamp>t),'backwards')
            check(not s['grant'] or s['first']==state['first'],'changed first')
            h,g,b=[state[k]-s[k] for k in ('hits','grant','breaks')]
            check(min(g,b)>=0 and g+b<=h,'inconsistent counters')
            windows.append(dict(from_B=p,to_B=progress,hits=h,grants=g,breaks=b,
                                from_ns=t,to_ns=stamp))
        last=(stamp,progress,state)
    active=[w for w in windows if w['grants']]
    return dict(last_grant_window=active[-1] if active else None,
                first_grant_window=active[0] if active else None,
                trailing_without_grants_B=progress-active[-1]['to_B'] if active else None,
                trailing_without_grants_ns=stamp-active[-1]['to_ns'] if active and timed else None,
                grants=state['grant'],windows=windows)


def sidecar(data):
    log=keeper(data['keeper_log'])
    check(data['profile']=='single' and data['isolated'] is True,'single NFS only')
    result=status(log,True)
    check(result['state']!='attribution_uncertain','attribution')
    a,z=[log['phases_ns'][k] for k in ('active','end')]
    total=data['nfsd_delta_B']
    check(type(total) is int and total>=264*MIB,'short')
    extra=data['edges']
    check(type(extra) is list and 0<len(extra)<=4096,'need intermediate snapshots')
    report=intervals([[a,0,log['ra'][1]],*extra,[z,total,log['ra'][2]]])
    check(any(w['to_B']>0 and w['to_B']<total for w in report['windows']),'endpoints only')
    return dict(keeper_sha256=log['keeper_sha256'],first_relative_page=result['first_relative_page'],
                source='isolated_NFSD_server_bytes',**report)


def guest(raw):
    check(hashlib.sha256(raw).hexdigest()=='8cf195311d1049060823ec4a902a4add9c483032d267c99b64cb3e515e311211','guest')
    state=[3,3,0,0,0,0,0,0]
    rows=[[None,0,state.copy()]]
    cuts=iter([16,32,64,96,112,116,117,118,120,128,160,192,224,256,264])
    cut=next(cuts)
    progress=0
    last=None
    for line in raw.splitlines():
        if not line.startswith(b'EV '):
            continue
        k,p,x,n,target,start,ok,total=map(int,line.split()[1:])
        if k==2:
            progress+=n
            if cut and progress>=cut*MIB:
                rows.append([None,progress,state.copy()])
                cut=next(cuts,None)
        elif k==3:
            state[2]+=1
        elif k==4:
            state[5]+=1
        elif k==6:
            state[3]+=1
            state[4]=state[4] or x
            last=dict(before_returned_B=progress,marker_page=x,expected_next=target)
            check(state[3]==total,'grant')
    check(not cut and state==[3,3,1586,202,266288,133,0,0],'coverage')
    rows.append([None,progress,state])
    return dict(source='guest_nfsd_read_return_order_no_clock',last_event=last,
                first_relative_page=state[4]-OFFSET//4096, **intervals(rows,False))


if __name__=='__main__':
    mode,path=sys.argv[1:]
    raw=Path(path).read_bytes()
    check(mode in ('guest','sidecar'),'mode')
    print(json.dumps(guest(raw) if mode=='guest' else sidecar(json.loads(raw)),indent=2))
