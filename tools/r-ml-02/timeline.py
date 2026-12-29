"""Diagnostic only, opt08 events kept separate from untraced durations."""
import json,sys
from pathlib import Path
from evaluate import sha,check,dump,PINS,FIELDS,one,plan

def collect(folder):
    sessions=[]
    for tag in ("C4","LDMIA"):
        d=folder/("trace-"+tag+"-start")
        hashes=json.loads((d/"end.json").read_text())
        check(all(sha(d/f)==hashes[f] for f in ("start.json","console")),"digest")
        text=(d/"console").read_text()
        check("FINISH rc=0" in text and "VERIFIED "+tag+" start raid1 2 1.0" in text,"receipt")
        records=[a.split() for a in text.splitlines() if a.split() and
                 a.split()[0] in FIELDS+["EVENTS","E","OBS","PAIR","DEC"]]
        sessions.append(dict(tag=tag,hashes=hashes,meta=json.loads((d/"start.json").read_text()),
                             records=records))
    return sessions

def analyse(sessions):
    out=[]
    for session,tag in zip(sessions,("C4","LDMIA"),strict=True):
        check(session["tag"]==tag and session["meta"]["kit"]["raid1.ko"]==PINS[tag+".ko"]
              and session["meta"]["boot"]["kernel"]==PINS["arch/arm/boot/zImage"],"identity")
        data=session["records"]
        ix=[i for i,a in enumerate(data) if a[0]=="POINT"]+[len(data)]
        check(len(ix)==3,"series")
        for (i,j),request in zip(zip(ix,ix[1:]),plan("trace",tag,"start"),strict=True):
            block=data[i:j]
            def numbers(key):
                return [list(map(int,r[1:])) for r in block if r[0]==key]
            lines=[a for a in block if a[0] in FIELDS]
            result=one(lines,request)
            check(not lines,"extra")
            ev=numbers("E")
            pairs=numbers("PAIR")
            (stamp,n,m,_,drains,fail),=numbers("OBS")
            check(numbers("EVENTS")==[[len(ev)]] and n==m==len(pairs)==1023 and fail==0,"trace")
            decisions=[r for r in numbers("DEC") if r[-1]==2]
            take=lambda k:[i for i,e in enumerate(ev) if e[1]==k]
            states=next([int(v) for col in a[1:] for v in col.split(",")] for a in block if a[0]=="STATES")
            check(len(states)==drains==len(decisions) and len(take(14))==64,"drains")
            windows=[]
            for a,b,c,state,dec in zip(take(5),take(6),take(7),states,decisions,strict=True):
                check(a<b<c and ev[a][2]==state>>5 and dec[2]==4,"window")
                switches=[idx for idx in range(b+1,c) if ev[idx][1]==2]
                who=0
                if switches:
                    check(ev[switches[0]+1][1]==70,"scheduler")
                    who=ev[switches[0]+1][2]
                windows.append(dict(drain=ev[a][0],resume=ev[b][0],end=ev[c][0],
                    pending_before=dec[3],active=dec[1],mask=state&31,admitted=state>>5,
                    give=(request[-1]>>(state&31))&1,first=who))
            base=numbers("SPAN")[0][0]
            samples=[]
            for r in numbers("LAT"):
                samples.extend(zip(r[1::2],r[2::2],strict=True))
            worst=result["worst"]
            t,duration=samples[worst]
            start=t+base
            end=start+duration
            subset=[(a-start,k,v) for a,k,v in ev if start<=a<end and k in (11,12,13,14,15,60,61)]
            active=[w for w in windows if w["drain"]<end and w["end"]>=start]
            prior=[w for w in windows if w["end"]<start]
            admitted=sum(start<=p[0]<end for p in pairs)
            closed=sum(start<=p[1]<end for p in pairs)
            out.append(dict(tag=tag,profile=request[0],phase=result,events=len(ev),start=start,
                issue_count=admitted,done_count=closed,worst_events=subset,intersect=active,
                last_before=prior[-1:] or None,windows=windows))
    return out

if __name__=="__main__":
    d=Path(sys.argv[1])
    path=d/"trace.json"
    if len(sys.argv)>2:
        path.write_text(json.dumps(collect(Path(sys.argv[2])),separators=(",",":"))+"\n")
    dump(d/"windows.json",analyse(json.loads(path.read_text())))
