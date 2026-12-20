"""Pre-ETH-T0 host experiments. No resident code. Run development before test."""
import argparse
import json
from pathlib import Path
from random import Random

from ml02.engine import Experiment, bind, timed_mac
from ml02.measure import execute, qualify
from ml02.scan import encoded, hashed, save
from ml02.workloads import production
from core.timed import Timed
from . import frontier, napi
from .lifetime import recycling

VISIBILITY = ("batch", "early")
CREDITS = ("c2",) + napi.NAMES
POLICIES = CREDITS + ("turn32", "rx100", "tx50")
ARMS = POLICIES + ("refill25", "refill50")
PLAN = ("trickle", "bulk", "rx", "duplex", "debt", "check",
        "alternating", "fanout", "mixed", "edge")
ROOT = Path(__file__).parent


def override(function, key, value):
    # FunctionType preserves positional defaults only. Keep the keyword-only API too.
    result = bind(function, key, value)
    result.__kwdefaults__ = function.__kwdefaults__
    return result


TURN32 = override(timed_mac.poll_steps, "TURN", 32)


def workload(index, replica, anchors):
    family = PLAN[index]
    seed = 930000 + index*1000 + replica
    rng = Random(seed)
    level = replica % 5
    scale = level+1
    phase = rng.choice((15, 98, 150, 247, 252, 320, 400, 402, 490))
    app = family == "mixed"
    provider = ("hardware", "software")[replica % 2] if app else None
    period, service = anchors[provider] if app else (rng.randrange(1000, 1700)*1000, None)
    batches = 3 if app else 6
    events = []
    holes = [16, 24, 32, 48, 64][level] if family == "debt" else 0
    for i in range(batches):
        start = i*period+rng.randrange(8000)
        tx, rx = {
            "trickle": (scale, 2),
            "bulk": (64+32*scale, 4),
            "rx": (6, 20*scale),
            "duplex": (24*scale, 18*scale),
            "debt": (16*scale, 48 if i == 0 else 17*scale),
            "check": (22*scale, 8*scale),
            "alternating": (38*scale, 4) if i%2 else (4, 20*scale),
            "fanout": (32*scale, 16*scale),
            "mixed": (12+scale*8, 3+scale*4),
            "edge": (63+(i%3), 38+level),
        }[family]
        if app:
            events.append((start, "app", 12288))
        if family in ("mixed", "check", "edge"):
            for j, offset in enumerate((60, 170, 250, 399, 402, 740)):
                events.append((start+offset*1000+rng.randrange(1000), "sata", j%2))
        slices = 8 if family == "fanout" else 1
        for j in range(slices):
            t = start+(rng.randrange(120000) if slices > 1 else 0)
            delay = (service+200000 if app else phase*1000)
            if family == "edge":
                delay = (320, 400, 402)[i%3]*1000
            events.extend(((t,"rx",rx//slices), (t+delay+rng.randrange(3000),"tx",tx//slices)))
    horizon = batches*period + 800000
    if max(t for t,_,_ in events) >= horizon or horizon > 20000000:
        raise ValueError("horizon")
    return dict(name=f"{family}-{replica:02d}", family=family, seed=seed, provider=provider,
                source_kind="simulated", split=("train" if index<6 else "validation" if index<8 else "test"),
                events=sorted(events), horizon_ns=horizon, holes=holes, app_ns=service,
                fault=1 if family=="debt" and replica%3==0 else None,
                cost=("low","mid","high")[replica%3], mask=(0,50,100)[(replica//3)%3],
                mmio=rng.choice((0,250,1000)), tail=rng.choice((0,200,600)),
                **{k+"_bytes":1024*sum(n for _,kind,n in events if kind==k) for k in ("tx","rx")})


class Lab(Experiment):
    def __init__(self, *args, arm, visibility, **kwargs):
        super().__init__(*args, **kwargs)
        self.visibility = visibility
        self.pending_timer = set()
        if arm == "turn32":
            self._poll = bind(Timed.poll, "poll_steps", TURN32)
        if arm in ("refill25", "refill50"):
            self.cost["refill_attempt"] = self.cost["refill_attempt"]*(100-int(arm[-2:]))//100
        if arm == "rx100":
            self.us["rx"] = 100
        if arm == "tx50":
            self.us["tx"] = 50
        self.longest = 0
        self.largest = 0
        self.tokens = []
        inner = self._poll.__globals__["poll_steps"]

        def observed(*args, **kw):
            steps = inner(*args, **kw)
            held = None
            attempted = 0
            attempt_start = None
            while True:
                try:
                    phase, count = next(steps)
                except StopIteration as result:
                    if held is not None or attempted:
                        raise RuntimeError("unfinished observation")
                    return result.value
                now = self.clock.now
                if held is not None and phase != "tx_desc":
                    self.longest = max(self.longest,now-held)
                    held = None
                if phase=="tx_lock":
                    held = now
                if phase=="tx_desc":
                    self.largest = max(self.largest,count)
                if attempted:
                    good = count if phase=="refill_publish" else 0
                    if good:
                        self.tokens.append((attempt_start,"publish",good))
                    if attempted>good:
                        self.tokens.append((attempt_start,"failure",attempted-good))
                    attempted = 0
                if phase=="refill_attempt":
                    attempted, attempt_start = count, now
                yield phase,count
                if phase=="rx_frame":
                    self.tokens.append((self.clock.now,"receive",count))
        self._poll = bind(self._poll,"poll_steps",observed)

    def external(self, kind, value):
        if self.visibility == "batch" or kind not in self.timers or self.us[kind]==0:
            return super().external(kind,value)
        # A ready descriptor can already be consumed during an older poll.
        # Only the delayed cause is held back. Do not mask an older latched cause.
        self.stats["offered_"+kind] += value
        mac = self.mac
        raw = "raw_"+kind
        previous = getattr(mac,raw)
        before = getattr(mac,kind)
        mac.arrive(**{kind:value})
        admitted = getattr(mac,kind)-before
        setattr(mac,raw,previous)
        self.arrivals[kind].extend([self.clock.now]*admitted)
        if admitted and kind not in self.pending_timer:
            self.pending_timer.add(kind)
            def expire():
                self.pending_timer.remove(kind)
                setattr(mac,raw,True)
                self.orion.drive(11,mac.line)
            self.clock.at(self.clock.now+1000*self.us[kind], kind+".timer", expire,
                          priority=20,resource="mac")

    def run(self, events, horizon):
        super().run(events,horizon)
        if self.status=="success" and self.pending_timer:
            self.status="timeout"
        return self


def replay(case, arm, visibility):
    machines = []
    def build(*args, **kw):
        m = Lab(*args, arm=arm, visibility=visibility, tail=case["tail"], mmio=case["mmio"], **kw)
        machines.append(m)
        return m
    run = override(execute,"Experiment",build)
    selector = napi.make(arm) if arm in napi.NAMES else None
    row = run(case, selector=selector, mask=case["mask"])
    m, = machines
    if row["oom_end"]:
        row["reasons"].append("oom_end")
    steps = [s["delta"] for s in m.decisions if s["delta"]]
    row["operations"] = {key:sum(d[key] for d in steps) for key in
                         ("collections","tx_calls","rx_calls","refill_calls","attempts","rearm")}
    row["operations"]["ext_reads"] = sum(len(s["ext_ns"]) for s in m.decisions)
    row["operations"]["tx_block_bound"] = 32 if arm=="turn32" else 16
    row["operations"]["refill_attempt_ns"] = m.cost["refill_attempt"]
    row["operations"].update(lock_span_ns=m.longest,tx_block_peak=m.largest)
    if arm=="c2" and not row["reasons"]:
        row["reuse"] = {}
        for hold in (0,100000,1000000,5000000):
            stats = recycling(m.tokens,hold,32)
            if (stats["fresh"]+stats["reused"]!=m.stats["refill_success"] or
                    stats["failed"]!=m.stats["alloc_errors"]):
                raise RuntimeError("refill accounting")
            row["reuse"][str(hold)] = stats
    return row


def paired(case, visibility):
    arms = {}
    for arm in ARMS:
        item = replay(case,arm,visibility)
        arms[arm] = qualify(item,arms["c2"]) if arm!="c2" else item
    return dict(name=case["name"], split=case["split"], family=case["family"], visibility=visibility,
                scenario=case, arms=arms)


def report(rows):
    results = {}
    for visibility in VISIBILITY:
        group = [r for r in rows if r["visibility"]==visibility]
        for kind,names in (("credits",CREDITS),("policies",POLICIES)):
            subset = [dict(r,arms={a:r["arms"][a] for a in names}) for r in group]
            stats = frontier.analyse(subset)
            stats.pop("cases")
            results[visibility+"_"+kind] = stats
    return results


def lock(source):
    return dict(source=hashed(source), policies=ARMS,
                code={f:hashed(ROOT/f) for f in ("campaign.py","frontier.py","napi.py","lifetime.py","PROTOCOL.md")})


def write_rows(path,cases):
    with path.open("x") as out:
        for case in cases:
            for visibility in VISIBILITY:
                out.write(encoded(paired(case,visibility))+"\n")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("stage",choices=["dev","test"])
    cli.add_argument("source",type=Path)
    cli.add_argument("dest",type=Path)
    a = cli.parse_args()
    anchors = production(a.source)
    dev = a.dest/"development.jsonl"
    test = a.dest/"test.jsonl"
    meta = a.dest/"gate.json"
    if a.stage=="dev":
        a.dest.mkdir(parents=True,exist_ok=False)
        write_rows(dev,(workload(i,j,anchors) for i in range(8) for j in range(50)))
        summary = report([json.loads(r) for r in dev.read_text().splitlines()])
        save(meta,dict(lock=lock(a.source),sha256=hashed(dev),summary=summary))
    else:
        gate = json.loads(meta.read_bytes())
        if (encoded(lock(a.source))!=encoded(gate["lock"]) or hashed(dev)!=gate["sha256"]
                or hashed(meta)!=hashed(ROOT/"results/gate.json")):
            raise ValueError("unapproved pre-test results")
        write_rows(test,(workload(i,j,anchors) for i in range(8,10) for j in range(50)))
        rows = [json.loads(r) for f in (dev,test) for r in f.read_text().splitlines()]
        traces = {encoded(r["scenario"]["events"]) for r in rows}
        if len(traces)!=500 or len(rows)!=1000:
            raise ValueError("trace duplication")
        summary = report(rows)
        for key,data in summary.items():
            if data["fixed"]!=gate["summary"][key]["fixed"]:
                raise ValueError("policy changed")
        save(a.dest/"final.json",dict(test_sha256=hashed(test),gate_sha256=hashed(meta),
             traces=len(traces),runs=len(rows)*len(ARMS),summary={k:r["splits"]["test"] for k,r in summary.items()}))


if __name__=="__main__":
    main()
