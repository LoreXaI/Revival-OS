"""Independent cumulative streams. Timestamps never assign an individual MD block to a device."""
from pathlib import Path
from statistics import median
from bisect import bisect_right as ix, bisect_left as left
from collections import Counter
import json
import sys
import launch
import ramp
from experiment import base,design
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from reduce import vector,require,decode,unpack,p95,peak


def hist(series):
    return dict(sorted(Counter(series).items()))


def stats(series):
    if not series:
        return None
    return dict(n=len(series),median=median(series),p95=p95(series),maximum=max(series))


def phase(rows,plan,extension):
    policy,limit,probe,delay,path,depth,post=plan
    x=unpack(rows)
    require((x["path"],x["policy"],x["probe"],x["lag_us"])==(path,policy,probe,delay),"label")
    sl=[vector(t,"SL") for t in rows[8:72]]
    ramp_ns,elapsed,wall,_,start,*_=vector(rows[7],"END")
    ready=start+ramp_ns
    finish=start+elapsed
    delivery=[start+r[6] for r in sl]
    returns=[t-r[3] for t,r in zip(delivery,sl)]
    out={k:x[k] for k in ("busy","reader_ms","wall_ms","raid_MiB_s","cpu_ms_MiB","p95_ms","ops","reads")}
    out.update(intervals_ns=[r[1] for r in sl],ready_ns=ready,finish_ns=finish,
               policy=policy,limit=limit,depth=depth,post=post,probe=probe,
               reader_MiB_s=8000/x["reader_ms"],max_ms=max(r[1] for r in sl)/1e6,
               aligned_p95_ms=p95([delivery[0]-ready]+[r[1] for r in sl[1:]])/1e6)
    if not probe:
        require(len(rows)==72,"disabled")
        return out
    a=72
    events=[]
    if extension:
        n,=vector(rows[a],"EVENTS")
        require(0<n<=16384,"overflow")
        events=[vector(t,"E") for t in rows[a+1:a+n+1]]
        require(all(p[0]<=q[0] for p,q in zip(events,events[1:])),"clock")
        a+=n+1
    origin,n,m,waits,drains,reject=vector(rows[a],"OBS")
    require(n==m==1023 and not reject,"dose")
    calls,done,active=zip(*(vector(t,"PAIR") for t in rows[a+1:a+1+n]))
    require(start<=origin<=calls[0] and done[-1]<=start+wall,"clock")
    require(all(c<=d for c,d in zip(calls,done)) and all(sorted(t)==list(t) for t in (calls,done)),"order")
    dec=[vector(t,"DEC") for t in rows[a+n+1:]]
    require(sum(d[-1]==2 for d in dec)==drains,"drains")
    prev=0
    checks=[]
    zeros=[]
    for j,(t,p,threshold,io,result) in enumerate(dec):
        k=left(calls,t)
        require(0<k<n and k%2==0 and k>prev,f"checkpoint {k} {prev} {t} {calls[k-1:k+1]}")
        require(threshold==(2 if post==3 and j and dec[j-1][-1]==2 else depth),"threshold")
        require((p<threshold*128)==(result==0) and result in (0,1,2),"gate")
        checks.append(k)
        if result==2:
            zeros.append((j,k,t,io))
            require(t<=done[k-1]<=calls[k] and active[k]==0,"empty")
        prev=k
    live=[d for d in dec if ready<d[0]<=finish]
    require(all(p%128==0 and io in (0,1) and p//128==k-ix(done,t)
                for k,(t,p,_,io,_) in zip(checks,dec)),"active vs callbacks")
    out.update(tail256_clean=done[-257]>finish and all(t<done[-257] for _,k,t,_ in zeros)
               and all(calls[k]<done[-257] for _,k,t,_ in zeros),
               tail256_ms=(done[-1]-done[-257])/1e6,
               at_ms=[ix(done,ready+t*1000000) for t in (50,100,125)],
               reader_at_ms=[ix(delivery,ready+t*1000000) for t in (50,100,125)],
               reader_tail_ms=(wall-elapsed)/1e6,
               detector_ties=sum(calls[k]==d[0] for k,d in zip(checks,dec)),
               live=len(live),skipped=sum(t[-1]==0 for t in live),at_drain=drains,
               steps=hist(b-a for a,b in zip(checks,checks[1:])),
               peak_blocks=[peak(done,t*1000000) for t in (10,20,100)],
               at_MiB=[ix(done,d) for d in delivery[7::8]],
               in_reader_MiB_s=(ix(done,finish)-ix(done,ready))*62500000/(finish-ready),
               pacing_waits=waits,active_at_DEC=hist(d[1]//128 for d in live))
    audit=[]
    if events:
        begins=[t-r[2] for t,r in zip(returns,sl)]
        audit=extra(events,zeros,calls,done,post,delivery,returns,out,ready,finish,begins)
    return dict(out,**aggregate(zeros,checks,dec,done,calls,delivery,returns,ready,finish,audit))


def aggregate(zeros,checks,dec,done,calls,delivery,returns,ready,finish,audit):
    items=[]
    for i,(j,k,t,io) in enumerate(zeros):
        zero=audit[i]["zero"] if audit else done[k-1]
        entry=next((v for v in range(j+1,len(dec)) if dec[v][-1]),None)
        during=ready<zero<finish
        mark=dec[entry][0] if entry is not None else None
        it=dict(index=k,done_callback=done[k-1],drain_ns=t,zero=zero,next_call_ns=calls[k],
                at_4MiB_boundary=k%64==0,pending=io,during=during,
                first_step=checks[j+1]-k if j+1<len(dec) else None,
                to_detector_blocks=checks[entry]-k if mark else None,
                to_detector_skips=(entry if mark else len(dec))-j-1,
                detector_ns=mark,
                grants_before_call=ix(delivery,calls[k])-ix(delivery,zero),
                read_returns_before_call=ix(returns,calls[k])-ix(returns,zero))
        if audit:
            it.update(audit[i])
        if during:
            next_sl=delivery[ix(delivery,zero)]
            it.update(next_delivery_ns=next_sl,
                      calls_before_delivery=left(calls,next_sl)-k,
                      completions_before_delivery=ix(done,next_sl)-k,
                      deliveries_to_detector=ix(delivery,mark)-ix(delivery,zero) if mark else None)
        items.append(it)
    live=[it for it in items if it["during"]]
    joint=[it for it in live if it["detector_ns"] and it["detector_ns"]<=finish]
    return dict(events=items,drains_in_reader=len(live),
        no_delivery=sum(not q["grants_before_call"] for q in live),
        no_read_return=sum(not q["read_returns_before_call"] for q in live),
        before_first_delivery=hist(q["calls_before_delivery"] for q in live),
        before_first_delivery_done=hist(q["completions_before_delivery"] for q in live),
        between_drains=hist(b["index"]-a["index"] for a,b in zip(live,live[1:])),
        from_trigger_us=stats([(q["zero"]-q["drain_ns"])/1000 for q in live]),
        to_call_us=stats([(q["next_call_ns"]-q["zero"])/1000 for q in live]),
        to_delivery_us=stats([(q["next_delivery_ns"]-q["zero"])/1000 for q in live]),
        to_detector_blocks=hist(q["to_detector_blocks"] for q in live if q["detector_ns"]),
        after_skips=hist(q["to_detector_skips"] for q in live),
        next_detector_in_reader=len(joint),
        deliveries_to_detector=hist(q["deliveries_to_detector"] for q in joint))

def extra(events,zeros,calls,done,post,delivery,returns,out,ready,finish,begins):
    def series(k):
        return [(t,v) for t,kind,v in events if kind==k]
    def times(k):
        return [t for t,v in series(k)]
    stamps={v:t for t,v in series(4)}
    submit=times(14)
    ends=times(15)
    require(len(submit)==64 and len(ends)==128 and all(v==131072 for t,v in series(14)),"bio count")
    complete=ends[1::2]
    require(all(a<=b<=c<=d<=f for a,b,c,d,f in zip(submit,ends[::2],complete,returns,delivery)) and
            all(d<=s for d,s in zip(delivery,submit[1:])),"bio order")
    require(len(zeros)==len(series(5))==len(series(6))==len(series(7)),"rounds")
    for k in (30,31,40,41):
        require(len(series(k))==(len(zeros) if post>=(4 if k<40 else 5) else 0),"controls")
    switches={k:times(k) for k in (1,2,3,11,12,13)}
    def count(k,s,e):
        return ix(switches[k],e)-ix(switches[k],s)
    for k in (20,22):
        result=series(k+1)
        require(len(result)==len(series(k)),"resched pairs")
        out[str(k)]=dict(total=len(result),need=sum(v for t,v in series(k)),
                         returned=sum(v for t,v in result),
                         switched=sum(count(2,t,u)>0 for t,(u,v) in zip(times(k),result)))
    out["switches"]={str(k):len(times(k)) for k in switches}
    out["poll_ns"]=stats([v for t,v in series(30)])
    reader=[(t,k,v) for t,k,v in events if k in (11,12,13)]
    out["end_to_return_us"]=stats([(b-a)/1000 for a,b in zip(complete,returns)])
    out["submit_to_end_us"]=stats([(b-a)/1000 for a,b in zip(submit,complete)])
    out["end_to_reader_in_us"]=stats([(switches[13][ix(switches[13],a)]-a)/1000
        for a,b in zip(complete,returns) if count(13,a,b)])
    result=[]
    dispatch=series(42)
    for i,(_,k,t,pending) in enumerate(zeros):
        before,rank=series(5)[i]
        zero=stamps[k]
        resume,need=series(6)[i]
        release,op=series(7)[i]
        nxt=calls[k]
        require(t<=before<=zero<=resume<=release<=nxt and rank==k and op==post,"edges")
        wake=next((v for v in switches[1] if zero<=v<=resume),None)
        back=next((v for v in switches[3] if zero<=v<=resume),None)
        def state(when):
            prev=next(((a,b) for u,a,b in reversed(reader) if u<=when),None)
            if not prev:
                return "unknown"
            if prev[0]==13:
                return "running"
            if prev[0]==11 or prev[1]==0:
                return "runnable"
            if ix(submit,when)>ix(complete,when):
                return "blocked_outstanding"
            return "blocked_other"
        last_wake=next((v for v in reversed(switches[1]) if before<=v<=resume),None)
        def position(u):
            if u>=finish:
                return "finished"
            if ix(begins,u)==ix(delivery,u):
                return "between"
            if ix(returns,u)>ix(delivery,u):
                return "verify"
            if ix(submit,u)>ix(complete,u):
                return "outstanding"
            if ix(complete,u)>ix(returns,u):
                return "after_endio"
            return "before_submit"
        q=dict(zero=zero,last_wake=last_wake,phase_zero=position(zero),phase_resume=position(resume),wait_begin=before,wake=wake,back=back,resume=resume,need=need,
               release=release,state_zero=state(zero),state_resume=state(resume),
               blocked_producer=count(2,before,resume),ordinary_inflight=ix(submit,zero)-ix(complete,zero),
               switch_in_action=count(2,resume,release),served_in_action=count(13,resume,release),
               service=count(13,zero,nxt),entered_before_call=ix(submit,nxt)-ix(submit,zero),
               ended_before_call=ix(complete,nxt)-ix(complete,zero),
               submit_during_drain=ix(submit,resume)-ix(submit,t),
               end_during_drain=ix(complete,resume)-ix(complete,t))
        for name,seq in (("reader_in",switches[13]),("submit",submit),("complete",complete),
                         ("reader_wake",switches[11]),("read_return",returns)):
            q[name]=next((u for u in seq if u>zero),None)
        if q["phase_zero"]=="after_endio":
            n=ix(complete,zero)-1
            q.update(prior_submit=submit[n],prior_complete=complete[n],
                     prior_wake=next((v for v in reversed(switches[11]) if complete[n]<=v<=zero),None))
        if post==2:
            q["cond"]=series(9)[i][1]
        if post>=4:
            q["poll"]=series(31)[i][1]
            q["probe_ns"]=series(30)[i][1]
        if post>=5:
            b,flags=series(40)[i]
            e,api=series(41)[i]
            first=next((v for u,v in dispatch if b<=u<=e),0)
            require((first!=0)==(count(2,b,e)>0),"handoff")
            q.update(alone=flags&1,tracked=bool(flags&2),api=api,first=first)
        require(not back or back>=zero,"producer")
        result.append(q)
    out["ordinary"]=dict(begins=begins,submit=submit,complete=complete,read_return=returns,delivery=delivery)
    return result


def boot(folder,tag,mode,which,plan):
    end=json.loads((folder/"end.json").read_text())
    require(end=={n:base.sha(folder/n) for n in ("console","start.json")},"seal")
    manifest=json.loads((folder/"start.json").read_text())
    pins={s.split()[1]:s.split()[0] for s in (base.HERE/"modules.sha256").read_text().splitlines()}
    extension=which!="grid"
    kernel=(Path(__file__).with_name(which+".sha256").read_text().splitlines()[-1].split()[0]
            if extension else "dd3137a16fbc7e9495ac08db75ed964e6057ff5e9f70579fd1f99e4df039ac05")
    require(manifest["boot"]["kernel"]==kernel and manifest["kit"]["raid1.ko"]==pins[tag+".ko"]
            and manifest["kit"]["note"]==pins[tag+".note"] and manifest["mode"]==mode and manifest["tag"]==tag,"pins")
    raw=(folder/"console").read_text()
    for marker in ("FINISH rc=0","IDENTITY "+tag,f"VERIFIED {tag} {mode} raid1 2 1.0"):
        require(raw.count(marker)==1,marker)
    if extension:
        expected="".join(" ".join(map(str,row))+"\n" for row in plan)
        from hashlib import sha256
        require(sha256(expected.encode()).hexdigest()==manifest["kit"]["phases"],"phase digest")
        require([int(s.split()[1]) for s in raw.splitlines() if s.startswith("POST ")]==[p[-1] for p in plan],"post")
    require(manifest["kit"]["timeline"]=="4f21a86aa876bc8e2c03acc5e3d836a2c78cc2f78a25947978dfbacb4865a659","reader")
    for i,r in enumerate(plan,1):
        require(raw.count(f"PHASE {i} "+" ".join(map(str,r[:6]))+"\n")==1,"phase")
    lines=decode(raw)
    pos=[i for i,line in enumerate(lines) if line.startswith("RUN ")]+[len(lines)]
    require(len(pos)==len(plan)+1 and not pos[0],"plan")
    rows=[phase(lines[a:b],p,extension) for a,b,p in zip(pos[:-1],pos[1:],plan,strict=True)]
    return dict(tag=tag,mode=mode,receipts=end,kernel=kernel,rows=rows)


def report(root,which):
    import target
    if which=="grid":
        return [boot(root/mode/f"{i:02}-{tag}",tag,mode,which,[(*r,0) for r in design(mode)])
                for mode,tags in (("ascending",("REF","C4")),("descending",("C4","REF")))
                for i,tag in enumerate(tags)]
    matrix={"resume":launch,"ramp":ramp,"target":target}[which].matrix
    return [boot(root/which/(mode+tag),tag,mode,which,matrix(mode))
            for mode in ("start","return") for tag in ("REF","C4") if tag=="C4" or which!="target"]


if __name__=="__main__":
    print(json.dumps(report(Path(sys.argv[1]),sys.argv[2]),sort_keys=True))
