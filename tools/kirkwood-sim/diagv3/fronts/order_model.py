"""Replay a strict window-at-a-time service envelope, not a drive forecast."""
from pathlib import Path
import json
import sys
import review as v


def schedule(run,ext,speeds,seek_us,command_us=50):
    # Counterfactual upper limit to per-window parallelism. Both FIFO queues
    # start together; all commands within a grant are ready simultaneously.
    # Moving from one grant to the next requires both to finish.
    n,start=run['growth']
    base=(start+32)*8
    groups=[[] for _ in range(n)]
    previous=[None,None]
    for e in run['events']:
        _,kind,lba,length,disk=e[:5]
        if kind!=4:
            continue
        pos,_=v.locate(ext,lba,length)
        if pos<base:
            previous[disk]=lba+length
        else:
            groups[(pos-base)//2048].append((lba,length,disk))
    total=common=jumps=0
    commands=0
    for g in groups:
        v.check(sum(x[1] for x in g)==2048,'size')
        end=[0,0]
        for x,length,d in g:
            jump=previous[d] is not None and x!=previous[d]
            jumps+=int(jump)
            end[d]+=jump*seek_us+command_us+length*1e6/(2048*speeds[d])
            commands+=1
            previous[d]=x+length
        total+=max(end)
        common+=min(end)
    return dict(elapsed_ms=round(total/1000,3),both_busy_ms=round(common/1000,3),
                discontinuities=jumps,commands=commands)


def model(data):
    rows=[]
    for layout in ['direct','reverse','frag']:
        group=data[layout]
        for speeds in ((80,80),(80,60),(80,40),(40,80)):
            for seek in (0,2000,5000,8000,12000):
                results={str(r['id']):schedule(r,group['ext'],speeds,seek)
                         for r in group['runs'] if r['growth']}
                rows.append(dict(layout=layout,speeds_MiB_s=speeds,seek_us=seek,
                                 command_us=50,by_arm=results))
    return dict(rows=rows,fit=False,scope='16 grants including unused tail. FIFO per drive, barrier per grant, no bus or consumers. No first seek on unused drive.')


if __name__=='__main__':
    p=Path(sys.argv[1])
    raw=json.loads((p/'sequence.json').read_text())
    out=p/'service.json'
    body=v.dump(model(raw))
    if sys.argv[2:]==['--write']:
        out.write_text(body)
    else:
        v.check(out.read_text()==body,'service')
