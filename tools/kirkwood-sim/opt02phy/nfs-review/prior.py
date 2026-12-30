"""Recompute the original reader/write overlap from the published N512 samples."""
from pathlib import Path
import math, json, hashlib, sys, bisect, itertools

def numbers(lines,label):
    return [list(map(int,l[len(label)+1:].split())) for l in lines if l.startswith(label+' ')]

def segment(block,role):
    first=next(i for i,s in enumerate(block) if s.startswith('RUN '+role+' '))
    return block[first:block.index('END-RUN',first)]

def delta(lines,label):
    a,b=numbers(lines,label)
    return [v-u for u,v in zip(a,b,strict=True)]

def summary(gaps):
    if len(gaps)!=128:
        raise ValueError('delivery count')
    report={}
    for step in (1,2,4,8):
        t=sorted(sum(gaps[j:j+step]) for j in range(0,len(gaps),step))
        report[str(step*64)]=[t[math.ceil(p*len(t)/100)-1]/1e6 for p in (50,90,95,99,100)]
    return report

def review(raw):
    if hashlib.sha256(raw).hexdigest()!='7e5b68c4e29bbb9e357d40d55a42906c42a5fd976fdf693da8c97447cd69ae7c':
        raise ValueError('wrong records')
    results=[]
    for boot,run in json.loads(raw).items():
        lines=run['records']
        idx=[i for i,l in enumerate(lines) if l.startswith('TEST ') and ' rw ' in l]+[len(lines)]
        for a,b in zip(idx,idx[1:]):
            block=lines[a:b]
            rd=segment(block,'RD')
            wr=segment(block,'WR')
            nr,r0,r1,r2,_=numbers(rd,'RUN RD')[0]
            nw,w0,w1,w2,_=numbers(wr,'RUN WR')[0]
            rg=numbers(rd,'GAPS')[0]
            wg=numbers(wr,'GAPS')[0]
            if not (nr==nw==8388608 and r1-r0==sum(rg) and w1-w0==sum(wg)):
                raise ValueError('dose')
            # The first outer proc3 observation follows the isolated WX fsync.
            # Ensure no WRITE was already in progress between that edge and RD.
            first,last=numbers(block,'proc3')
            prior,after=numbers(rd,'RPC proc3')
            if first[8]!=prior[8] or first[22]!=prior[22]:
                raise ValueError('prior activity')
            results.append(dict(order=boot,profile=block[0].split()[1],
                    rpc_write_in_rd=after[8]-prior[8],rpc_write_pair=last[8]-first[8],
                    rpc_commit_in_rd=after[22]-prior[22],io_written_in_rd=delta(rd,'IO io')[1],
                    write_md_sectors_during_rd=delta(rd,'MD')[6],
                    client_write_steps_by_last_read=bisect.bisect_right(list(itertools.accumulate(wg,initial=w0)),r1)-1,
                    start_skew_ms=(w0-r0)/1e6,rd_stop_to_first_fsync_ms=(w1-r1)/1e6,
                    fsync_ms=(w2-w1)/1e6,rd_ms=(r1-r0)/1e6,
                    pair_ms=(max(w2,r2)-min(w0,r0))/1e6,
                    reader_p50_90_95_99_max_ms_by_KiB=summary(rg)))
    if len(results)!=12 or any(x['rpc_write_in_rd'] or x['rpc_commit_in_rd'] or x['io_written_in_rd'] or
                 x['rd_stop_to_first_fsync_ms']<=0 or x['rpc_write_pair']<=0 for x in results):
        raise ValueError('original overlap')
    return results

if __name__=='__main__':
    print(json.dumps(review(Path(sys.argv[1]).read_bytes()),sort_keys=True,indent=2))
