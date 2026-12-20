"""Finite counterfactual, synthetic cached GET vs two PCIe maintenance streams."""
from collections import Counter
from hashlib import sha256
from heapq import heappop, heappush
from itertools import product
import json
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "arbiter.py"
PIN = "c00845706ef4bc57f787cf7e8c73cd5e9273851dedd33d7d4bd1737c754a990d"
if sha256(SOURCE.read_bytes()).hexdigest() != PIN:
    raise RuntimeError("changed K6 arbiter")
Arbiter = runpy.run_path(str(SOURCE))["Arbiter"]

PERIOD, COUNT, TX, BLOCK, PAGE = 400000, 64, 16384, 131072, 4096
DISK_TAIL, ETH_TAIL = 20000, 2000
PROFILES = ("off", "none", "low", "high")
PHASES = (0, 40000, 150000, 300000)
HOLDS = (50000, 3200000)
COSTS = (500, 8000)
PAGES = (4, 8)
ARMS = ("copy", "pace", "loan", "both")


def check(ok, label):
    if not ok:
        raise ValueError(label)


def peak(intervals):
    changes = Counter()
    for start, end, size in intervals:
        check(0 <= start <= end and size > 0, "invalid lifetime")
        changes[start] += size
        changes[end] -= size
    cur = high = 0
    for t in sorted(changes):
        cur += changes[t]
        check(cur >= 0, "premature release")
        high = max(cur, high)
    check(cur == 0, "leak")
    return high


def run(profile, phase_ns, hold_ns, pin_ns, pages, arm):
    """Fixed windows. All latencies start before any deliberate delay."""
    check(arm in ARMS and phase_ns >= 0 and hold_ns >= 0 and pin_ns >= 0
          and pages in PAGES, "bad input")
    loan, pace = arm in ("loan", "both"), arm in ("pace", "both")
    bus = Arbiter(profile)
    # Events sorted by ns, then SATA 0/1, CPU copy, Ethernet TX, then generation.
    queue = []
    for i in range(COUNT):
        now = i * PERIOD
        heappush(queue, (now, 0, i))
        heappush(queue, (now + (PERIOD//2 if pace else 0), 1, i))
        heappush(queue, (now + phase_ns, 2, i))
    cpu_free = core = copy_stall = service = waits = grants = 0
    done = [{}, {}, {}]
    sources, staging = [], []
    while queue:
        when, kind, i = heappop(queue)
        demand = i * PERIOD
        if kind == 2:
            if when < cpu_free:
                heappush(queue, (cpu_free, kind, i))
                continue
            if loan:
                charge = 1000 + pages * pin_ns
                cpu_free = when + charge
            else:
                # The single staging pass holds the core through the FIFO wait.
                r = bus.reserve(when, "stage", TX * 2)
                service += r.bus_ns + r.memory_ns
                waits += r.queue_ns
                grants += 1
                copy_stall += r.queue_ns
                cpu_free = r.end_ns + 6000
                sources.append((when, cpu_free, pages * PAGE))
            core += cpu_free - when
            heappush(queue, (cpu_free, 3, i))
            continue
        if kind == 3:
            r = bus.reserve(when, "GE0", TX, ETH_TAIL)
            stream = 2
            demand += phase_ns
            if loan:
                sources.append((when - (1000 + pages * pin_ns), r.end_ns + hold_ns, pages * PAGE))
            else:
                start, _, _ = sources[i]
                staging.append((start, r.end_ns + hold_ns, TX))
        else:
            r = bus.reserve(when, "PCIe." + str(kind), BLOCK, DISK_TAIL)
            stream = kind
        service += r.bus_ns + r.memory_ns
        waits += r.queue_ns
        grants += 1
        check(i not in done[stream] and r.end_ns >= demand, "bad completion")
        done[stream][i] = r.end_ns - demand
    check(all(set(d) == set(range(COUNT)) for d in done), "incomplete")
    check(len(sources) == COUNT and len(staging) == (0 if loan else COUNT), "buffers")
    high = max(peak((i*PERIOD, i*PERIOD + delays[i], 1) for i in range(COUNT))
               for delays in done[:2])
    check(high <= 31, "NCQ bound")
    end = max((i * PERIOD + (phase_ns if k == 2 else 0) + v)
              for k, d in enumerate(done) for i, v in d.items())
    check(core <= end and (profile not in ("low","high") or service <= end),
          "resource conservation")
    latencies = [sorted(d.values()) for d in done]
    frame = COUNT * PERIOD
    return dict(cpu_ns=core, cpu_copy_queue_ns=copy_stall, service_ns=service,
                sum_queue_ns=waits, grants=grants, peak_source_B=peak(sources),
                peak_extra_B=peak(staging), peak_live_B=peak(sources + staging),
                source_B_ns=sum((b-a)*s for a,b,s in sources),
                ncq_pending_max=high, logical_bytes=[BLOCK*COUNT, BLOCK*COUNT, TX*COUNT],
                bus_payload_B=(2*BLOCK + TX*(1 if loan else 3))*COUNT,
                tx_p95_ns=latencies[2][(95*COUNT-1)//100], tx_p99_ns=latencies[2][-1],
                disk_p99_ns=[d[-1] for d in latencies[:2]],
                disk_missed=sum(v > PERIOD for d in done[:2] for v in d.values()),
                drain_ns=max(0, end - frame), finish_ns=end)


def cases():
    for params in product(PROFILES, PHASES, HOLDS, COSTS, PAGES):
        record = dict(zip(("profile","phase_ns","hold_ns","pin_ns","pages"), params))
        arms = {arm:run(*params, arm) for arm in ARMS}
        check(all(a["logical_bytes"] == arms["copy"]["logical_bytes"]
                  for a in arms.values()), "different useful work")
        yield dict(record, arms=arms)


def report(rows):
    by_profile = {}
    for p in PROFILES:
        by_profile[p] = {}
        for arm in ARMS[1:]:
            totals = Counter()
            for row in rows:
                if row["profile"] != p:
                    continue
                ref, alt = row["arms"]["copy"], row["arms"][arm]
                totals["n"] += 1
                totals["cpu_lower"] += alt["cpu_ns"] < ref["cpu_ns"]
                totals["tx_sooner"] += alt["tx_p99_ns"] < ref["tx_p99_ns"]
                totals["pinned_more"] += alt["peak_source_B"] > ref["peak_source_B"]
                totals["peak_live_more"] += alt["peak_live_B"] > ref["peak_live_B"]
                totals["disk_later"] += max(alt["disk_p99_ns"]) > max(ref["disk_p99_ns"])
                totals["disk_deadline_miss"] += alt["disk_missed"] > 0
                a = ("cpu_ns", "tx_p99_ns", "peak_live_B")
                costs = [alt[k] - ref[k] for k in a]
                costs.extend(x-y for x,y in zip(alt["disk_p99_ns"], ref["disk_p99_ns"]))
                totals["dominates"] += max(costs) <= 0 and min(costs) < 0
            by_profile[p][arm] = totals
    return dict(synthetic=True, measured=False, sha256=sha256(Path(__file__).read_bytes()).hexdigest(),
                arbiter_sha256=PIN, rows_sha256=sha256(rows_bytes(rows)).hexdigest(),
                groups=len(rows), runs=len(rows)*len(ARMS), comparisons=by_profile,
                example=[row for row in rows if row["profile"] == "high" and
                         row["phase_ns"] == 40000 and row["hold_ns"] == max(HOLDS)
                         and row["pin_ns"] == min(COSTS) and row["pages"] == max(PAGES)])


def rows_bytes(rows):
    return "".join(json.dumps(r,sort_keys=True,separators=(",",":"))+"\n" for r in rows).encode()


if __name__ == "__main__":
    dataset = list(cases())
    if len(sys.argv) > 1:
        with open(sys.argv[1], "xb") as f:
            f.write(rows_bytes(dataset))
    print(json.dumps(report(dataset), indent=2, sort_keys=True))
