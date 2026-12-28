# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic whole-service sensitivity, integer ns. One CPU, one CESA, one or two links."""

from collections import deque
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from heapq import heappop, heappush
from itertools import count, pairwise

from qk01.mem03.socket.utility import profile
from sim07.network import MIB, WRITE, cost
from sim07c.bridge import check

MS = 1000000
DOSE = 16 * MIB


@dataclass(frozen=True)
class Peer:
    name: str
    depth: int
    credit: int
    ack_us: int
    interval_ms: int = 0
    phase_ms: int = 0
    stall_ms: int = 0
    port: int = 0
    path: str = "wire"
    service: str = "smb1"


DESK = Peer("desktop", 1, 16, 192)
FAST = Peer("short", 2, 4, 16)
STATION = Peer("workstation", 4, 32, 128)
BACK = Peer("backup", 8, 8, 64, service="nfs")
MOBILE = Peer("notebook", 2, 4, 192, stall_ms=55)
MEDIA = Peer("video", 1, 4, 96, interval_ms=125)
RADIO = replace(STATION, name="wireless", path="variable")
DEV = {
    "desktop": [DESK],
    "fast": [FAST],
    "parallel": [STATION],
    "backup": [BACK],
    "same": [STATION, BACK],
    "sync": [STATION, replace(BACK, port=1)],
}
RESERVE = {
    "notebook": [MOBILE],
    "media": [MEDIA],
    "radio": [RADIO],
    "offset": [STATION, replace(BACK, phase_ms=23, port=1)],
    "mixed": [MOBILE, replace(BACK, phase_ms=7)],
    "intermittent": [
        replace(FAST, name=str(i), depth=1, interval_ms=1500, phase_ms=i * 7)
        for i in range(8)
    ],
}


@lru_cache(None)
def prices(service, variant):
    size = {"smb1": MIB, "smb8": 8 * MIB, "nfs": WRITE}[service]
    c = cost(service, size, variant=variant)
    n = size // WRITE
    return (
        n,
        round(1000 * c.worker_us),
        round(1000 * c.cesa_us),
        round(1000 * c.network_us / n),
        round(c.link_us * 1000 / n),
        round(c.wait_us * 1000),
        c.irqs,
        c.polls,
    )


def pct(seq):
    return sorted(seq)[(95 * len(seq) - 1) // 100]


def run(
    peers,
    slots=1,
    variant="base",
    saving_ns_MiB=0,
    cap=None,
    quantum=WRITE,
    autonomous=True,
):
    """Reservations expire only at the final ACK. One producer per connection."""
    check(1 <= slots <= 4 and quantum in (WRITE, 4 * WRITE) and peers, "domain")
    ids = count()
    events = []

    def add(t, kind, idx=-1, k=0):
        heappush(events, (t, next(ids), kind, idx, k))

    cpu = 0
    engine = 0
    link = [0, 0]
    queue = deque()
    active = False
    work = 0
    background = 0
    monitor = []
    maintenance = []
    traffic = []

    completed = []
    delays = []
    used = peak = 0
    buffer_ns = 0
    occupancy_ns = 0
    prev = 0

    def task(tag, i, t, n, meta=0):
        queue.append((tag, i, t, n, meta))

    def admit(i, t):
        nonlocal used, peak
        f = traffic[i]
        p = f["peer"]
        n = f["n"]
        if f["busy"] or f["left"] == 0 or f["inflight"] >= min(p.depth, slots):
            return
        if cap is not None and f["inflight"] and used + n * WRITE > cap:
            return
        if t < f["next"]:
            return
        f["next"] = t + p.interval_ms * MS
        f["left"] -= 1
        f["inflight"] += 1
        used += n * WRITE
        peak = max(peak, used)
        f["busy"] = True
        f["birth"].append(t)
        task("prep", i, t, f["prep"], n)
        if p.interval_ms and f["left"]:
            add(f["next"], "release", i)

    def launch(i, t):
        f = traffic[i]
        p = f["peer"]
        while f["wire"] < p.credit and f["available"]:
            f["available"] -= 1
            f["wire"] += 1
            task("net", i, t, f["net"])

    for i, p in enumerate(peers):
        n, w, crypto, net, line, wait, irq, polls = prices(p.service, variant)
        check(min(p.credit, p.depth) > 0 and DOSE % (n * WRITE) == 0, "profile")
        saving = (
            round(saving_ns_MiB * n * WRITE / MIB) if p.service.startswith("smb") else 0
        )
        check(0 <= saving < w, "saving")
        traffic.append(
            {
                "peer": p,
                "n": n,
                "prep": w - saving + (0 if autonomous else crypto),
                "crypto": crypto if autonomous else 0,
                "net": net,
                "line": line,
                "wait": wait,
                "left": DOSE // (n * WRITE),
                "next": p.phase_ms * MS,
                "busy": False,
                "wire": 0,
                "available": 0,
                "inflight": 0,
                "birth": deque(),
                "received": 0,
                "delivered": [],
                "data": [],
                "returns": [],
                "irq": irq,
                "polls": polls,
            }
        )
        add(p.phase_ms * MS, "release", i)
    # Identical finite background dose, including all pending maintenance.
    for i in range(200):
        add(i * 2 * MS, "query")
        add(i * 2 * MS, "md")
    while events:
        t, _, kind, i, k = heappop(events)
        occupancy_ns += used * (t - prev)
        prev = t
        f = traffic[i]
        p = f["peer"]
        if kind == "release":
            admit(i, t)
        elif kind in ("query", "md"):
            task(kind, -1, t, 25000 if kind == "query" else 350000)
        elif kind == "requeue":
            task("prep", i, *k)
        elif kind == "prepared":
            f["busy"] = False
            ready = t
            if f["crypto"]:
                engine = max(engine, t) + f["crypto"]
                ready = engine
            add(ready + f["wait"], "encrypted", i)
            admit(i, t)
        elif kind == "encrypted":
            f["available"] += f["n"]
            launch(i, t)
        elif kind == "sent":
            # Reverse ACKs replenish credit in groups. No reordering or loss.
            port = p.port
            start = max(link[port], t)
            delays.append(start - t)
            scale = 4 if p.path == "variable" and (start // (30 * MS)) % 3 == 1 else 1
            finish = start + scale * f["line"]
            link[port] = finish
            add(finish, "data", i)
        elif kind == "data":
            f["received"] += 1
            f["data"].append(t)
            q = p.ack_us * 1000
            ack = (t + q - 1) // q * q + 30000
            if p.stall_ms:
                anchor = ack // (150 * MS) * 150 * MS
                ack = max(ack, anchor + p.stall_ms * MS)
            add(ack, "ack", i, f["received"])
        elif kind == "ack":
            f["wire"] -= 1
            if k % f["n"] == 0:
                f["delivered"].append(t)
                completed.append(t)
                used -= f["n"] * WRITE
                f["inflight"] -= 1
                age = t - f["birth"].popleft()
                buffer_ns += age * f["n"] * WRITE
                f["returns"].append(age)
                admit(i, t)
            launch(i, t)
        elif kind == "free":
            active = False
        elif kind == "query_done":
            monitor.append(t - k)
        elif kind == "md_done":
            maintenance.append(t)
        else:
            raise ValueError(kind)
        check(used >= 0, "memory")
        # Dispatch after all events with the same timestamp.
        if queue and not active and (not events or events[0][0] > t):
            tag, j, stamp, n, meta = queue.popleft()
            piece = (
                min(n, round(traffic[j]["prep"] * quantum / (traffic[j]["n"] * WRITE)))
                if tag == "prep"
                else n
            )
            end = t + piece
            cpu += piece
            if j < 0:
                background += piece
            else:
                work += piece
            if piece < n:
                # The remaining work is requeued at the end of this quantum.
                add(end, "requeue", j, (stamp, n - piece, meta))
            else:
                add(
                    end,
                    {
                        "prep": "prepared",
                        "net": "sent",
                        "query": "query_done",
                        "md": "md_done",
                    }[tag],
                    j,
                    stamp,
                )
            active = True
            add(end, "free")
    check(
        not queue
        and not used
        and occupancy_ns == buffer_ns
        and len(monitor) == len(maintenance) == 200
        and cpu == work + background
        and cpu <= t,
        "drain",
    )
    total = DOSE * len(peers) // MIB
    rows = []
    for f in traffic:
        n = f["n"]
        p = f["peer"]
        a = f["delivered"]
        check(
            len(a) * n * WRITE == DOSE
            and a == sorted(a)
            and not any(
                f[k] for k in ("birth", "wire", "left", "inflight", "available")
            ),
            "flow",
        )
        gaps = [y - x for x, y in pairwise([p.phase_ms * MS, *a])]
        rows.append(
            {
                "first": a[0] - p.phase_ms * MS,
                "first_data": f["data"][0] - p.phase_ms * MS,
                "last": a[-1],
                "p95": pct(gaps),
                "maximum": max(gaps),
                "pauses": sum(x >= 500 * MS for x in gaps),
                "residence_p95": pct(f["returns"]),
                "common": [
                    a[(i * MIB + n * WRITE - 1) // (n * WRITE) - 1]
                    for i in range(1, 17)
                ],
                "irq": f["irq"] * len(a),
                "polls": f["polls"] * len(a),
            }
        )
    return {
        "cpu_ns_MiB": cpu // total,
        "work_ns_MiB": work // total,
        "peak_B": peak,
        "mean_B": occupancy_ns // t,
        "retained_B": used,
        "first_ns": rows[0]["first"],
        "finish_ns": max(completed),
        "full_ns": t,
        "MiB_s": round(1e9 * total / max(completed), 6),
        "full_MiB_s": round(1e9 * total / t, 6),
        "wait_link_p95": pct(delays),
        "query_p95": pct(monitor),
        "query_max": max(monitor),
        "md_200ms": sum(v <= 200 * MS for v in maintenance),
        "md_finish": maintenance[-1],
        "drain_ns": t - max(completed),
        "flows": rows,
    }


def compare(a, b):
    def safe(x, y):
        return y - x <= max(MS, x * 0.1)

    gain = (a["full_ns"] / b["full_ns"] - 1) * 100
    ok = (
        gain >= 5
        and b["cpu_ns_MiB"] <= a["cpu_ns_MiB"]
        and safe(a["query_p95"], b["query_p95"])
        and b["md_200ms"] >= a["md_200ms"] - 1
        and all(
            safe(x["p95"], y["p95"])
            for x, y in zip(a["flows"], b["flows"], strict=True)
        )
    )
    return {
        "gain_pct": round(gain, 4),
        "extra_B": b["peak_B"] - a["peak_B"],
        "interest": ok,
    }


def matrix(group):
    result = {}
    for name, peers in group.items():
        rows = []
        for variant in ("base", "low", "high"):
            cases = {
                "reference": run(peers, variant=variant),
                "ahead": run(peers, 2, variant),
                "large": run(peers, 4, variant),
                "pressure": run(peers, 2, variant, cap=0),
            }
            check(cases["reference"] == cases["pressure"], "fallback")
            del cases["pressure"]
            if variant == "base":
                cases.update(
                    batch=run(peers, 2, quantum=4 * WRITE),
                    no_engine=run(peers, autonomous=False),
                    no_engine_ahead=run(peers, 2, autonomous=False),
                )
            rows.append(
                {
                    "variant": variant,
                    "cases": cases,
                    "contrast": compare(cases["reference"], cases["ahead"]),
                }
            )
        result[name] = {"peers": [asdict(p) for p in peers], "rows": rows}
    return result


def report():
    return {
        "cost_transfer": accounting(),
        "development": matrix(DEV),
        "reserve": matrix(RESERVE),
        "geometry": {
            name: {
                str(m): {
                    str(d): run([replace(p, service="smb" + str(m))], d) for d in (1, 2)
                }
                for m in (1, 8)
            }
            for name, p in (("desk", DESK), ("station", STATION))
        },
        "afalg": {
            str(m): profile([m * MIB] * (49 // m) + ([MIB] if m == 8 else []))
            for m in (1, 8)
        },
        "savings": {
            str(s): run([STATION], 2, saving_ns_MiB=s)
            for s in (0, 250000, 1000000, 4000000)
        },
    }


def accounting():
    """Counterfactuals after the primary contrast. No fit to guest throughput."""
    out = {}
    for name in ("parallel", "same", "sync", "desktop"):
        peers = DEV[name]
        ref = run(peers, 2)
        cases = {}
        for price in (250000, 1000000, 4000000):
            fast = run(peers, 2, saving_ns_MiB=price)
            # One SMB stream. Defer the removed cost as serial, mandatory cleanup
            # after *all* resources drain. No new arrivals during that cleanup.
            due = price * (DOSE // MIB)
            check(ref["cpu_ns_MiB"] == fast["cpu_ns_MiB"] + price // len(peers), "debt")
            cases[str(price)] = {
                "eliminated": fast,
                "transferred_same_cpu": ref["full_MiB_s"],
                "deferred": {
                    "extra_ns": due,
                    "full_MiB_s": round(
                        1e9 * len(peers) * DOSE / MIB / (fast["full_ns"] + due), 6
                    ),
                    "cpu_ns_MiB": ref["cpu_ns_MiB"],
                },
                "engine_charged_to_cpu": run(
                    peers, 2, saving_ns_MiB=price, autonomous=False
                ),
            }
        out[name] = {"reference": ref, "cases": cases}
    return out
