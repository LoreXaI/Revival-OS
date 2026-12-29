"""Reconstruct the synthetic secondary matrix from a portable numeric extract."""
from pathlib import Path
import json
import sys
import panel
import services
from reduce import reduce_cell, _check as check, _digest as digest
from context import bucket

DOSE = 130944
KEYS = "CELL MAP EDGE B C MIX PROGRESS GATES JOB STATES YIELDS COUNTS".split()
VOLUME = "PROGRESS VOLUME COUNTS STATES YIELDS DELIVERY".split()


def extract(root,name):
    tag,order = name.split("-")
    service = name in services.SERVICES
    mode = "services" if service else order
    path = root/name
    raw = {k:(path/k).read_bytes() for k in ("console","start.json")}
    hashes = json.loads((path/"end.json").read_text())
    check({k:digest(v) for k,v in raw.items()}==hashes,"receipt")
    start = json.loads(raw["start.json"])
    lines = [s.strip() for s in raw["console"].decode().splitlines() if s.strip()]
    for marker in ("NEGATIVE-ABI","NEGATIVE-SHA","IDENTITY "+tag,
                   f"VERIFIED {tag} {mode} raid1 2 1.0","FINISH rc=0",
                   "Pass 5: Checking group summary information"):
        check(lines.count(marker)==1, marker)
    check(all(k+": OK" in lines for k in start["kit"]),"kit")
    check(lines.count("payload: OK")==4 and any("[2/2] [UU]" in s for s in lines),"health")
    check(any("System halted" in s or "Power down" in s for s in lines),"shutdown")
    notices = [s for s in lines if s.endswith(": FAIL")]
    check(not notices or service and notices==["Shutting down NFS daemon: FAIL"],"service failure")
    if service:
        check(all(s in lines for s in ("Starting NFS daemon: OK","Starting NFS mountd: OK",
              "Shutting down NFS mountd: OK","Shutting down NFS services: OK",
              "Stopping NFS statd: OK","Stopping rpcbind daemon: OK")), "service state")
    keys = VOLUME if service else KEYS
    records = [s for s in lines if s.split()[0] in keys]
    size, = (int(s.split()[1]) for s in lines if s.startswith("SIZE "))
    return dict(name=name,start=start,receipt=hashes,records=records,size=size,notices=notices)


def admit(b):
    tag,order = b["name"].split("-")
    service = b["name"] in services.SERVICES
    start = b["start"]
    kit = start["kit"]
    check(start["tag"]==tag and start["mode"]==("services" if service else order)
          and start["case"]==["raid1",2,"1.0"],"profile")
    check(kit["raid1.ko"]==panel.PINS[tag+".ko"] and kit["note"]==panel.PINS[tag+".note"]
          and start["boot"]["kernel"]==panel.PINS["arch/arm/boot/zImage"],"pins")
    check(digest((json.dumps(start,indent=2,sort_keys=True)+"\n").encode())
          == b["receipt"]["start.json"],"start digest")
    if service:
        check(kit["services.sh"]==digest(services.script(order).encode()),"service selection")
    else:
        plan = "".join(" ".join(map(str,row))+"\n" for row in panel.matrix(order))
        check(kit["phases.sh"]==digest(panel.phases().encode())
              and kit["plan"]==digest(plan.encode()),"matrix")
    return tag,order


def read(rows,name):
    row = rows.pop(0).split()
    check(row[0]==name,name)
    return row[1:]


def counts(rows,pool):
    actual,values = read(rows,"COUNTS")
    a = list(map(int,values.split(",")))
    check(actual==str(pool) and len(a)==20 and min(a)>=0 and not any(a[:3]+a[14:19]),"light")
    init = 64 if pool else 32
    check(a[3]==a[4]==a[5] and a[7]==a[9]==init and not a[8],"balance")
    check(a[6]==a[10]==1023 and 0<a[13]<=32 and a[4]>=init and
          a[4]-init+a[11]+a[12]==1023 and a[19]<=1023,"requests")
    check((a[11]+a[19]==1023 if pool else a[11]==0),"reserve")
    return dict(fresh=a[4]-init,preallocated=a[11],reserve=a[12],peak=a[13],floor=a[19])


def phase(data,size,params):
    k,r,w,m,pool = params
    check(list(map(int,read(data,"CELL")))==list(params[:4]),"order")
    c = {"params":list(params[:4])}
    for key in ["MAP"]*4+["EDGE","B","C"]*2+["MIX","PROGRESS","GATES","JOB","JOB","STATES","YIELDS"]:
        values = read(data,key)
        if key=="PROGRESS":
            done,sep,whole = values
            check(sep=="/" and int(whole)==size and size-DOSE<=int(done)<=size,"progress")
            mark = int(done)-(size-DOSE)
            continue
        if key=="EDGE":
            check(values.pop(1)=="cpu","clock")
        if key=="STATES":
            values = " ".join(values).replace(","," ").split()
        c.setdefault(key,[]).append(list(map(int,values)))
    # Kind 1 has one disk actor. Account separately for the CPU worker.
    jobs = c["JOB"]
    result = reduce_cell(size,dict(c,JOB=jobs[:1]) if k==1 else c)
    actors = []
    for i,(ident,n,end,*t) in enumerate(jobs):
        check(i==ident and len(t)==n==64 and min(t)>0 and sum(t)<=end<=c["MIX"][0][1],"work")
        slow = [x for x in t if x>=10000000]
        actors.append(dict(ms=end/1e6,p95=sorted(t)[60]/1e6,max=max(t)/1e6,
                           sum_ms=sum(t)/1e6,pauses=len(slow),pause_ms=sum(slow)/1e6))
    idx = bucket(size-DOSE)
    g = result["gates"]
    check(g[5]==g[6]==idx and g[13]==g[14]==bucket(r*2048),"indices")
    app = max(j["ms"] for j in actors)
    states = [v>>5 for v in c["STATES"][0]]
    check(all(y-x>=4 for x,y in zip(states,states[1:])),"depth")
    total = result["total_ms"]
    return dict(case=f"{k}-{r}-{w}",profile=next(a for a,p in panel.PROFILES.items() if p==(pool,m)),
                jobs=actors,app_ms=app,total_ms=total,tail_ms=round(total-app,6),
                ticks=result["ticks"],cpu_ms_MiB=round(result["ticks"]*10*2048/DOSE,5),
                rate=round(DOSE/2048*1000/total,6),reported_sectors=mark,
                indices=[idx,bucket(r*2048),None if k==1 else bucket(w*2048)],
                write_waits=g[17],write_wait_ms=g[18]/1e6,drains=len(states),
                gap4=sum(y-x==4 for x,y in zip(states,states[1:])),yields=len(result["positions"]),
                pool=counts(data,pool))


def mixed(b):
    tag,order = admit(b)
    data = b["records"].copy()
    check(b["size"]==393088,"dose")
    rows = [dict(phase(data,b["size"],p),helper=tag,order=order) for p in panel.matrix(order)]
    check(not data,"extra lines")
    return rows


def transport(b):
    tag,profile = admit(b)
    expected_pool,mask = panel.PROFILES[profile]
    out = []
    data = b["records"].copy()
    check(b["size"]==DOSE,"service size")
    for service in ("RAM311","SMB311","NFS3"):
        completed,volume = [],[]
        for _ in range(2):
            marker = read(data,"PROGRESS")
            if marker == ["none"]:
                completed.append(None)
            else:
                value,sep,total = marker
                check(sep=="/" and int(total)==DOSE and 0<=int(value)<=DOSE,"range")
                completed.append(int(value))
            stat = list(map(int,read(data,"VOLUME")))
            check(len(stat)==17,"stat")
            volume.append(stat[2])
        ac = counts(data,expected_pool)
        states = list(map(int," ".join(read(data,"STATES")).replace(","," ").split()))
        y, = map(int,read(data,"YIELDS"))
        check(len(states)<512 and sum((mask>>(x&31))&1 for x in states)==y,"yields")
        check(read(data,"DELIVERY")==[service],"cmp")
        delta = volume[1]-volume[0]
        check(delta>=0 and (service!="RAM311" or delta==0) and
              (service!="SMB311" or delta>=16384),"volume")
        out.append(dict(helper=tag,profile=profile,service=service,progress=completed,
                        md_read_sectors=delta,pool=ac,drains=len(states),yields=y))
    check(not data,"extra service record")
    return out


def metrics(row):
    d = {k:row[k] for k in ("app_ms","total_ms","ticks","rate")}
    for i,job in enumerate(row["jobs"]):
        d.update({str(i)+k:job[k] for k in ("ms","p95","max")})
    return d


def compare(rows):
    index = {(r["case"],r["order"],r["helper"],r["profile"]):r for r in rows}
    pairs = [("C4"+c,"LDMIA"+c) for c in "ABCD"]
    pairs += [(h+a,h+b) for h in ("C4","LDMIA") for a,b in ("AB","CD","AC","BD")]
    for case in sorted({r["case"] for r in rows}):
        for src,dst in pairs:
            warnings,delta = [],{}
            for order in ("start","return"):
                a,b = [metrics(index[case,order,s[:-1],s[-1]]) for s in (src,dst)]
                change = {k:100*(b[k]/v-1) for k,v in a.items()}
                flags = [k for k,x in change.items() if k not in ("rate","ticks")
                         and x>(10 if k.endswith("max") else 5)]
                if src[:-1]==dst[:-1] and src[-1]+dst[-1] in ("AB","CD") and change["rate"] < -5:
                    flags.append("rate")
                warnings.append(flags)
                delta[order] = dict(percent={k:round(x,4) for k,x in change.items()},over=flags)
            yield dict(case=case,baseline=src,candidate=dst,orders=delta,
                       repeated=sorted(set(warnings[0])&set(warnings[1])))


def report(boots):
    check([b["name"] for b in boots]==panel.BOOTS+list(services.SERVICES),"coverage")
    check(all(b["start"]["boot"]==boots[0]["start"]["boot"] for b in boots),"boot pins")
    check(len({b["start"]["kit"]["worker"] for b in boots[:4]})==1,"worker identity")
    rows = [r for b in boots[:4] for r in mixed(b)]
    return dict(rows=rows,comparisons=list(compare(rows)),
                notices={b["name"]:b["notices"] for b in boots if b["notices"]},
                services=[r for b in boots[4:] for r in transport(b)])


if __name__=="__main__":
    path = Path(sys.argv[1])
    if len(sys.argv)==3:
        samples = [extract(Path(sys.argv[2]),name) for name in panel.BOOTS+list(services.SERVICES)]
        report(samples)
        with path.open("x") as f:
            print(json.dumps(samples,sort_keys=True,indent=2),file=f)
    print(json.dumps(report(json.loads(path.read_text())),sort_keys=True,indent=2))
