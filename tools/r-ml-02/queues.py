"""Post-selection. Only constant-dose synthetic read streams with two known extents."""
from pathlib import Path
import gzip,json,re,sys
from bisect import bisect_left
from collections import Counter
import latency as l
from evaluate import FIELDS,ORDERS,T,check,sha,dump,collect,plan,one

BACK=("file-start","ram-start","ram-return","file-return")
def sectors():
    return [22530+256*i+(8192 if i>=48 else 0) for i in range(64)]

def host(folder,timed):
    raw=(folder/"host").read_bytes().splitlines(True)
    sizes=[0]
    reads=[]
    markers=[]
    wanted=set(sectors())
    for i,line in enumerate(raw):
        sizes.append(sizes[-1]+len(line))
        m=re.match(rb"scsi_disk_dma_command_READ Read \(sector (\d+), count 256\)",line)
        if m and int(m[1]) in wanted:
            reads.append((i,int(m[1])))
        if b'command 53 ' in line: markers.append([i,"flush"])
        for event in ("lsi_scripts_timer_start","lsi_scripts_timer_triggered","tb_flush"):
            if line.startswith(event.encode()): markers.append([i,event])
    check([s for i,s in reads]==sectors()*24,"host alignment")
    clocks=[]
    if timed:
        ss=[json.loads(line) for line in (folder/"scheduler").read_text().splitlines()]
        size=[v for t,u,x,v in ss]
        check(size==sorted(size),"trace growth")
        calls=[]
        for line in (folder/"sync").read_text().splitlines():
            if "SIG" in line:continue
            m=re.fullmatch(r"\d+\s+(\d+)\.(\d{6})\s+(?:fdatasync|fsync)\(\d+\)\s+= 0 <0\.(\d{6})>",line)
            check(m,line)
            calls.append((int(m[1])*10**9+int(m[2])*1000,int(m[3])))
        for start in (1024,1280):
            at=next(i for i,k in markers if i>reads[start][0] and k=="flush")
            j=bisect_left(size,sizes[at+1])
            low,high=ss[j-1][0],ss[j][1]
            # Bracket, in the host time domain only. Include slack for trace buffering.
            near=[[(a-low)//1000,b] for a,b in calls if low-20000000<=a<=high+30000000]
            a=next(j for j,r in enumerate(ss) if r[0]>=low-24000000)
            b=next(j for j,r in enumerate(ss) if r[0]>=high+34000000)
            stats=[{tid:wait for tid,cpu,wait,n in r[2]} for r in ss[a:b+1]]
            common=set.intersection(*(set(x) for x in stats))
            check(common,"no scheduler coverage")
            clocks.append(dict(first_flush_line=at,bracket_us=(high-low)//1000,
                fdatasync_offset_duration_us=near,window_us=(ss[b][1]-ss[a][0])//1000,
                thread_wait_ns=sorted(stats[-1][p]-stats[0][p] for p in common),
                transient_threads=len(set.union(*(set(x) for x in stats))-common)))
    return dict(reads=reads,markers=markers,clocks=clocks)

def extract(root):
    for group,names in (("back",BACK),("second/timed",BACK[:2])):
        for name in names:
            d=root/group/name
            h=json.loads((d/"receipt.json").read_text())
            h.update(json.loads((d/"end.json").read_text()))
            check(all(sha(d/k)==v for k,v in h.items()),"input")
            data=(d/"console").read_text()
            check(all(data.count(k)==1 for k in ("NEGATIVE-ABI","NEGATIVE-SHA","FINISH rc=0",
                "Pass 5:","VERIFIED LDMIA "+name.split("-")[1]+" raid1 2 1.0")),"receipt")
            keys=FIELDS+["RET","EVENTS","E","OBS","PAIR","DEC","IDLE0","IDLE1"]
            records=[s.split() for s in data.splitlines() if s.split() and s.split()[0] in keys]
            yield dict(name=name,group=group,meta=json.loads((d/"start.json").read_text()),
                hashes=h,records=records,host=host(d,group!="back"))

def analyze(block,row):
    skip=sum(r[:1]==["E"] and r[2]=="14" for r in block)==255
    detail=l.diagnostic(block,row,"dispatch",skip_first=skip)
    ev=[list(map(int,r[1:])) for r in block if r[0]=="E"]
    def select(k):return [(t,v) for t,j,v in ev if j==k]
    def stamps(k,v):return [t for t,val in select(k) if val==v]
    def payload(k):return [v for t,v in select(k)]
    check([v&0xffffff for v in payload(80)]==(sectors()*4)[int(skip):],"guest alignment")
    check(payload(97)==payload(98)==list(range(8192,130944,8192)),"progress")
    delays=[]
    for val,n in Counter(payload(90)).items():
        sub=[t for t,v in select(89) if (v&~255)==val]
        done=stamps(90,val)
        if len(sub)==n and all(a<=b for a,b in zip(sub,done)) and all(a<=b for a,b in zip(done,sub[1:])):
            delays.extend(b-a for a,b in zip(sub,done))
    flush=[]
    for v in (53,309):
        spans=list(zip(stamps(95,v),stamps(96,v),strict=True))
        check(len(spans)==15 and all(a<b for a,b in spans),"sync count")
        flush.append([b-a for a,b in spans])
    base=int(next(r[1] for r in block if r[0]=="SPAN"))
    x=detail["worst"]
    a=base+x["at"]
    key,=[v for t,v in select(80) if a<=t<a+x["ns"]]
    issue,=[t for t in stamps(82,key+(3<<24)) if a<=t<a+x["ns"]]
    ok,val=next((t,v) for t,v in select(85) if t>=issue)
    ticks=[t for t,v in select(99)]
    previous=max((t for t in ticks if t<=issue),default=None)
    return dict(skip_first=skip,worst=x,first_flush0_relative_ns=stamps(95,53)[0]-a,
        first_progress_relative_ns=select(97)[0][0]-a,driver_return=[val,ok-issue],
        phase_ns=issue-previous if previous else None,
        ticks_during_driver=sum(issue<=t<issue+x["driver"] for t in ticks),
        flush_ns=flush,markers={k:len(select(k)) for k in range(85,101)},
        refusals=[sum(v!=0 for v in payload(k)) for k in (85,86)],
        run_ms=Counter(v&63 for v in payload(89)),pending=sum(bool(v&192) for v in payload(89)),
        paired=len(delays),max_run_ns=max(delays,default=None))

def report(inputs):
    out=[]
    pins={f:h for h,f in (s.split() for s in (T/"queueprobe.sha256").read_text().splitlines())}
    for b,name in zip(inputs,BACK+BACK[:2],strict=True):
        m=b["meta"]
        order=name.split("-")[1]
        timed=len(out)>=4
        check(b["name"]==name and b["group"]==("second/timed" if timed else "back"),"order")
        check(m["mode"]==order and m["case"]==["raid1",2,"1.0"] and m["tag"]=="LDMIA"
              and m["boot"]["kernel"]==pins["arch/arm/boot/zImage"] and
              all(m["kit"][dst]==pins["LDMIA"+ext] for dst,ext in (("raid1.ko",".ko"),("note",".note"))),"pin")
        r=b["records"]
        i=r.index(["IDLE0"])
        j=r.index(["IDLE1"])
        idle=r[i+1:j]
        times=[int(t) for v in idle if v[0]=="LAT" for t in v[3::2]]
        check(len(times)==1024 and min(times)>0 and (i==0 if order=="start" else j==len(r)-1),"idle")
        def delta(name):
            a,c=[int(v[3]) for v in idle if v[0]==name]
            return c-a
        check(delta("B")+delta("C")==256*1024,"idle sectors")
        r=r[:i]+r[j+1:]
        ix=[i for i,v in enumerate(r) if v[0]=="POINT"]+[len(r)]
        h=b["host"]
        reads=h["reads"]
        check([s for i,s in reads]==sectors()*24,"host")
        marks=h["markers"]
        phases=[]
        todo=[v for v in plan("gate","LDMIA",order) if v[0] in "BD"]
        for n,((i,j),request) in enumerate(zip(zip(ix,ix[1:]),todo,strict=True)):
            block=r[i:j]
            lines=[v for v in block if v[0] in FIELDS]
            row=one(lines,request,diagnostic=True)
            check(not lines and row["balance"]==0,"phase")
            q=analyze(block,row)
            start=(1024 if order=="start" else 0)+n*256
            stream=[v[0] for v in reads[start:start+256]]
            around=[(t,k) for t,k in marks if stream[0]<=t<stream[-1]]
            first=next(t for t,k in around if k=="flush")
            after=bisect_left(stream,first)
            if timed:
                clock=h["clocks"][n]
                check(clock["first_flush_line"]==first,"host sync")
                q["host"]=clock
            phases.append(dict(label=row["label"],first_read_after_flush_marker=after,
                stream=Counter(k for t,k in around),
                near=Counter(k for t,k in around if stream[after-2]<=t<=stream[min(255,after+2)]),
                **q))
        out.append(dict(name=name,timed=timed,idle_max_ns=max(times),phases=phases,
                        boot=Counter(k for t,k in marks)))
    return out

if __name__=="__main__":
    d=Path(sys.argv[1])
    path=d/"queue-samples.json.gz"
    if len(sys.argv)>2:
        root=Path(sys.argv[2])
        with path.open("wb") as stream,gzip.GzipFile(filename="",mode="wb",fileobj=stream,mtime=0) as z:
            z.write(json.dumps(list(extract(root)),separators=(",",":")).encode())
        dump(d/"ram-samples.json",collect(root/"ramcontrol",("headroom",)))
    dump(d/"queues.json",report(json.loads(gzip.decompress(path.read_bytes()))))
    boots=json.loads((d/"ram-samples.json").read_text())
    for b in boots:b["records"]=b.pop("points")
    dump(d/"ram.json",l.report(boots,panels=[("headroom",t,o) for t,o in ORDERS]))
