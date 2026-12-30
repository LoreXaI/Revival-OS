from pauses import analyse,tx_trace,rx_trace
"""Read existing GE1 sender records only, without control traffic."""
from pathlib import Path
import json
import sys
from frames import peer
from transport import segments
from replay import require

RINGS=(128,128,256,160,160,256,128)

def cadence(row,i):
    profile=('free','burst')[i%2]
    require((row['position'],row['profile'],row['planned_ring'])==(i,profile,RINGS[i//2]),'position')
    require(row['status']=='ok' and row['mib']==256 and row['block_bytes']==65536,'dose')
    stats=peer(row)
    stats["pauses"]=analyse(**tx_trace(row),burst=profile=="burst")
    starts=row.get('batch_start_ns',[])
    stats.update(index=i,profile=profile,planned_ring=RINGS[i//2])
    if profile=='burst':
        ends=row['blocks_done_ns'][7::8]
        require(len(starts)==len(ends)==512,'burst count')
        require(row['begin_ns']<=starts[0] and all(s<=t for s,t in zip(starts,ends)),'start')
        require(all(t<=s for t,s in zip(ends,starts[1:])),'batch order')
        intervals=sorted(b-a for a,b in zip(starts,starts[1:]))
        require(min(intervals)>=10000000,'catch-up')
        stats.update(batch_ms={str(q):intervals[(511*q-1)//100]/1e6 for q in (50,95,99,100)})
    else:
        require(not starts,'free')
    return stats

def paired(tx,rx,i):
    stats=cadence(tx,i)
    require(rx["mode"]=="full" and rx["verified"] is True,"integrity")
    stats["receiver_pauses"]=analyse(**rx_trace(rx),mss=stats["pauses"]["mss"],burst=i%2==1)
    return stats

def extract(folder):
    series=[]
    session=None
    for i in range(14):
        path=folder/f"{i:02}-{('free','burst')[i%2]}.tx.json"
        tx=json.loads(path.read_bytes())
        if not i: session=tx['session_prefix']
        require(session==tx['session_prefix'],'session')
        stats=cadence(tx,i)
        stats['transport']=segments(tx,{})
        series.append(stats)
    return series

if __name__=='__main__':
    print(json.dumps(extract(Path(sys.argv[1])),indent=2,sort_keys=True))
