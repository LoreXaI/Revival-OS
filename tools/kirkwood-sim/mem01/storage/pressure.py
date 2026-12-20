"""Finite marginal admission model. No data or code from a running device."""
from collections import Counter, deque
import csv
from hashlib import sha256
from heapq import heappop, heappush
from itertools import count, product
import json
from pathlib import Path
import sys

from replay import REV, RAW, PINS, arbiter, check

PAGE = 4096
FRAME = 2_000_000
FRAMES = 8
NET_EACH = 8
HOT = 32
RAM = 144
MODES = ("copy","loan","aligned")
CHUNKS = (0,32,8)  # pages per member


class Memory:
    """Track disjoint groups of unique page IDs, with one map per group at a time."""
    def __init__(self, budget):
        self.budget = budget
        self.resident, self.maps = {}, {}
        self.live = self.mapped = self.high = self.map_high = 0
        self.page_ns = self.mapped_ns = self.map_count = 0
        self.at_window = 0

    def get(self, now, key, pages):
        check(key not in self.resident and pages>0 and self.live+pages<=self.budget,"bad ownership")
        self.resident[key] = (now,pages)
        self.live += pages
        self.high = max(self.high,self.live)

    def put(self, now, key):
        check(key not in self.maps and key in self.resident,"free of mapped or dead pages")
        start,pages = self.resident.pop(key)
        check(now>=start,"time travel")
        self.page_ns += (now-start)*pages
        if start<=FRAME*FRAMES<now:
            self.at_window += pages
        self.live -= pages

    def map(self, now, key):
        check(key not in self.maps and key in self.resident,"bad map")
        start,pages = self.resident[key]
        check(now>=start,"too early")
        self.maps[key] = now
        self.map_count += pages
        self.mapped += pages
        self.map_high = max(self.mapped,self.map_high)

    def unmap(self, now, key):
        check(key in self.maps and key in self.resident,"bad unmap")
        start = self.maps.pop(key)
        check(now>=start,"too early")
        pages = self.resident[key][1]
        self.mapped_ns += (now-start)*pages
        self.mapped -= pages

    def finish(self):
        check(not self.maps and not self.resident and self.mapped==self.live==0,"leak")
        check(self.map_high<=self.high and self.mapped_ns<=self.page_ns,"double count")


def run(Arbiter,profile,hold,sync,worker,rx,chunk,mode,*,pin=500,phase=40000,reverse=0):
    check(mode in MODES and chunk in CHUNKS and min(hold,sync,worker,rx)>=0,"bad input")
    budget = RAM-worker-rx
    result = dict(profile=profile,hold_ns=hold,sync_ns=sync,worker_pages=worker,rx_delta_pages=rx,
                  chunk_pages=chunk,mode=mode,budget_pages=budget)
    requests = {}
    groups = []
    for frame in range(FRAMES):
        for j in range(32//chunk if chunk else 0):
            ident = ("disk",frame,j)
            requests[ident] = (frame*FRAME+j*FRAME*chunk//32, 2*chunk)
        for j in range(NET_EACH):
            ident = ("tx",frame,j)
            source = 4 if j%2==reverse else 8
            loan = mode=="loan" or (mode=="aligned" and source==4)
            requests[ident] = (frame*FRAME+j*FRAME//NET_EACH+phase, source+(0 if loan else 4))
            groups.append((ident,source,loan))
    tx = {i:(pages,loan) for i,pages,loan in groups}
    floor = max(size for stamp,size in requests.values())
    result["minimum_pages"] = floor
    if budget < floor:
        return dict(result,status="not_admissible")
    bus,mem = Arbiter(profile),Memory(budget)
    queue,waiters,cpu,serial = [],deque(),deque(),count()
    def event(t,op,i):
        heappush(queue,(t,next(serial),op,i))
    for ident,(when,_) in requests.items():
        event(when,"demand",ident)
    cpu_busy = False
    media_idle = 0
    outstanding = Counter()
    retired = {}
    waits,latencies = [],[]
    totals = Counter()
    while queue:
        t,_,op,i = heappop(queue)
        when,size = requests[i]
        if op=="demand":
            waiters.append(i)
        elif op=="send":
            cpu_busy = False
            if i in tx:
                source,loan = tx[i]
                if not loan:
                    mem.put(t,(i,"source"))
                key = (i,"source" if loan else "stage")
                mem.map(t,key)
                ticket = bus.reserve(t,"GE0",4*PAGE,2000)
                event(ticket.end_ns,"tx_done",i)
            else:
                for port in (0,1):
                    mem.map(t,(i,port))
                # Both members read in parallel. Each member serializes successive reads.
                media_idle = max(media_idle,t)+40000+chunk*PAGE*10**9//(100*1024**2)
                event(media_idle,"disk_dma",i)
        elif op=="disk_dma":
            for port in (0,1):
                ticket = bus.reserve(t,f"pcie{port}",chunk*PAGE,20000)
                event(ticket.end_ns,"disk"+str(port),i)
        elif op in ("disk0","disk1"):
            port = int(op[-1])
            mem.unmap(t,(i,port))
            outstanding[i] -= 1
            if not outstanding[i]:
                cpu.append(("compare",i))
        elif op=="tx_done":
            mem.unmap(t,(i,"source" if tx[i][1] else "stage"))
            cpu.append(("release_tx",i))
        elif op=="release_tx":
            cpu_busy = False
            event(t+hold,"free",i)
            latencies.append(t-when)
            retired[i] = t
        elif op=="free":
            mem.put(t,(i,"source" if tx[i][1] else "stage"))
        elif op=="compare":
            cpu_busy = False
            for port in (0,1):
                mem.put(t,(i,port))
            retired[i] = t
        else:
            raise ValueError(op)
        while waiters:
            head = waiters[0]
            ready,needed = requests[head]
            if mem.live+needed>budget:
                break
            waiters.popleft()
            waits.append(t-ready)
            if head in tx:
                pages,loan = tx[head]
                mem.get(t,(head,"source"),pages)
                if not loan:
                    mem.get(t,(head,"stage"),4)
            else:
                for port in (0,1):
                    mem.get(t,(head,port),chunk)
                outstanding[head] = 2
            cpu.append(("send",head))
        if not cpu_busy and cpu:
            task,job = cpu.popleft()
            if job in tx:
                pages,loan = tx[job]
                mapped = pages if loan else 4
                if task=="release_tx":
                    cost = 1000+mapped*sync
                elif loan:
                    cost = 1000+pages*(pin+sync)
                else:
                    ticket = bus.reserve(t,"stage",8*PAGE)
                    cost = ticket.end_ns-t+6000+mapped*sync
                    totals["stage_bus_bytes"] += 8*PAGE
            elif task=="send":
                cost = 2000+2*chunk*sync
            else:
                ticket = bus.reserve(t,"compare",2*chunk*PAGE)
                cost = ticket.end_ns-t+2000+2*chunk*sync
            totals["cpu_ns"] += cost
            totals["sync_ns"] += (mapped if job in tx else 2*chunk)*sync
            cpu_busy = True
            event(t+cost,task,job)
    mem.finish()
    check(not waiters and not cpu_busy and not cpu and not any(outstanding.values()),"no progress")
    check(set(retired)==set(requests) and len(waits)==len(requests),"lost requests")
    check(len(latencies)==len(tx) and totals["cpu_ns"]<=t,"service conservation")
    n_disk = len(requests)-len(tx)
    check(mem.map_count==n_disk*2*chunk+sum(pages if loan else 4 for _,pages,loan in groups),
          "incorrect map count")
    compare = [max(end for key,end in retired.items() if key[:2]==("disk",f))-FRAME*f
               for f in range(FRAMES)] if chunk else []
    return dict(result,status="completed",peak_pages=mem.high,
                cache_displaced=max(0,HOT+mem.high-budget),tail_pages=mem.at_window,
                peak_mapped=mem.map_high,page_ns=mem.page_ns,mapped_ns=mem.mapped_ns,
                mapped_pages=mem.map_count,max_admit_ns=max(waits),blocked=sum(bool(x) for x in waits),
                cpu_ns=totals["cpu_ns"],sync_cpu_ns=totals["sync_ns"],staging_B=totals["stage_bus_bytes"],
                tx_p99_ns=max(latencies),raid_last_ns=max(compare,default=None),
                late_frames=sum(x>FRAME for x in compare),
                tx_B=len(tx)*4*PAGE,disk_B=n_disk*2*chunk*PAGE,
                drain_ns=max(0,t-FRAME*FRAMES))


def rows(Arbiter):
    for args in product(("low","high"),(50000,3200000),(100,2000),(0,32),(0,32,64,96),CHUNKS,MODES):
        yield run(Arbiter,*args)


def compare(control,alternative):
    summary = Counter()
    for a,b in zip(control,alternative,strict=True):
        summary["pairs"] += 1
        if a["status"]!="completed" or b["status"]!="completed":
            summary["newly_admitted" if b["status"]=="completed" else "excluded"] += 1
            continue
        check(a["tx_B"]==b["tx_B"] and a["disk_B"]==b["disk_B"],"different payloads")
        summary["paired_ok"] += 1
        diff = [b[k]-a[k] for k in ("cpu_ns","tx_p99_ns","peak_pages","raid_last_ns")
                if a[k] is not None]
        summary["dominates"] += max(diff)<=0 and min(diff)<0
        summary["cpu_lower"] += diff[0]<0
        summary["tx_later"] += diff[1]>0
        summary["ram_higher"] += diff[2]>0
        summary["cache_worse"] += b["cache_displaced"]>a["cache_displaced"]
        summary["cache_better"] += b["cache_displaced"]<a["cache_displaced"]
        summary["raid_later"] += len(diff)==4 and diff[3]>0
    return dict(summary)


def report(data):
    summary = {}
    for chunk in CHUNKS:
        subset = [r for r in data if r["chunk_pages"]==chunk]
        summary[str(chunk)] = dict(rows=len(subset),refused=sum(r["status"]!="completed" for r in subset),
                  cache_pressure=sum(r.get("cache_displaced",0)>0 for r in subset),
                  late=sum(r.get("late_frames",0)>0 for r in subset))
    picks = {m:[r for r in data if r["mode"]==m] for m in MODES}
    for mode in MODES[1:]:
        summary[mode] = compare(picks["copy"],picks[mode])
    summary["smaller_chunks"] = compare(*([r for r in data if r["chunk_pages"]==k] for k in (32,8)))
    return summary


if __name__=="__main__":
    A = arbiter(sys.argv[1])
    output = Path(sys.argv[2])
    output.mkdir(parents=True,exist_ok=False)
    data = list(rows(A))
    raw = output/"pressure.csv"
    with raw.open("x",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=data[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)
    note = dict(schema="mem01-pressure-v1", source_kind="synthetic", base=REV, pins=PINS, history=RAW,
                script=sha256(Path(__file__).read_bytes()).hexdigest(),
                rows=len(data),raw=sha256(raw.read_bytes()).hexdigest(), results=report(data))
    (output/"pressure.json").write_text(json.dumps(note,sort_keys=True,indent=2)+"\n")
