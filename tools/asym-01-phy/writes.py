"""NFSv3 N256 RAM fixture. Sender time ends at fsync, before reread."""
from replay import require

ORDER=('single','new','truncate','extend','rewrite')
BLOCK=262144
LONG=16777253

def transfer(tx,rpc,marker_bytes=None):
    case=tx['case']
    require(case in ORDER and tx['fsync_completed'] is True and tx['verified'] is True,'case or result')
    n=BLOCK if case=='single' else LONG
    offset=BLOCK if case=='extend' else 0
    require(tx['completed_bytes']==tx['write_size']==n and tx['offset']==offset,'dose')
    require(tx['expected_post_sha256']==tx['post_sha256'],'content')
    times=[]
    start=tx['write_start_ns']
    last=start
    left=n
    for op in tx['writes']:
        size=min(BLOCK,left)
        require(size>0 and op['requested']==op['written']==size and op['offset']==offset,'pwrite')
        require(last<=op['start_ns']<=op['end_ns'],'order')
        last=op['end_ns']
        times.append((last-op['start_ns'])/1e6)
        offset+=size
        left-=size
    sync=tx['fsync_start_ns']
    end=tx['fsync_end_ns']
    require(left==0 and last<=tx['write_end_ns']<=sync<=end<=tx['verification_start_ns'] and end>start,'clock')
    times.sort()
    result=dict(case=case,bytes=n,write_fsync_ms=(end-start)/1e6,fsync_ms=(end-sync)/1e6,
                MiB_s=n/(2**20)*1e9/(end-start),
                pwrite_ms={str(q):times[(q*len(times)-1)//100] for q in (50,95,99,100)})
    wr=rpc.get('WRITE',{})
    valid=(wr.get('major_timeouts')==0 and wr.get('errors',0)==0 and
           wr.get('operations')==wr.get('transmissions')==1)
    if (case=='single' and valid and marker_bytes==4 and wr.get('bytes_sent',0)>=n+4):
        h=wr['bytes_sent']-n-4
        if h%4==0:
            result['xdr_prefix_B']=h
    return result
