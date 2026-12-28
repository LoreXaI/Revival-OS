# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional inverse constructions for B2. Neither a Linux replay nor a fit."""

import json
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import product

from sim07.network import MIB, MSS
from sim07b.episodes import B2
from sim07b.retrans import PUBLIC, digest

from .bridge import check
from .progress import read

PLAN = "63c2956d341890d340b8ea85c78ce83ed6e3086688ab3fa0777c1feccda1e60b"
WITNESS = "6bf1abcf742edf7cfb5aee10d9db899742187bfe4afc3c7a1f9e61e4d1de707b"
MS = 1_000_000
WIRE = (MSS + 90) * 8  # ns, 1 Gbit/s
TIMERS = (200, 210, 220, 240)
DELAYS = (*range(100, 2001, 100), 3000, 5000, 7000)
CAPS = (64, 256, 512)
FINAL = (0, 10)


def source():
    raw = (PUBLIC / "witness.json").read_bytes()
    check(digest(raw) == WITNESS, "witness")
    frames = json.loads(raw)["frames"]
    pairs = json.loads((PUBLIC.parents[1] / "sim07c/v1/windows.json").read_bytes())[
        "pairs"
    ]
    out = {}
    for run in read("eth06/live-92-v1/physical.json")["admitted"]:
        name = run["id"]
        if name not in frames:
            continue
        row = frames[name]
        a, b = pairs[name]["samples"]
        check(
            pairs[name]["sha256"] == row["pair"]
            and a["snd_mss"] == b["snd_mss"] == MSS,
            "pair",
        )
        check(
            a["unacked"] == b["unacked"] == 0 and row["sizes"].count(MIB + 136) == 49,
            "edges",
        )
        delta = {k: b[k] - a[k] for k in a}
        nas, pc = run["tcp"]["nas"], run["tcp"]["pc"]
        check(sum(row["sizes"]) == nas["bytes_acked"] == pc["bytes_received"], "volume")
        data = delta["data_segs_out"] - delta["pc_data_segs_in"]
        forward = delta["segs_out"] - delta["pc_segs_in"]
        reverse = delta["pc_segs_out"] - delta["segs_in"]
        out[name] = {
            "pair_sha256": row["pair"],
            "frames": len(row["sizes"]),
            "base": sum((n + MSS - 1) // MSS for n in row["sizes"]),
            "pc_data_in": delta["pc_data_segs_in"],
            "reverse_sent": delta["pc_segs_out"],
            "reverse_in": delta["segs_in"],
            "rto_us": [a["rto"], b["rto"]],
            "cwnd": [a["snd_cwnd"], b["snd_cwnd"]],
            "snd_wnd_B": [a["snd_wnd"], b["snd_wnd"]],
            "rto_time_ms": delta["total_rto_time"],
            "target": {
                "data_gap": data,
                "forward_gap": forward,
                "reverse_gap": reverse,
                "retrans": nas["total_retrans"],
                "retrans_B": nas["bytes_retrans"],
                "ooo": pc["rcv_ooopack"],
                "dsack": nas["dsack_dups"],
                "timeouts": nas["total_rto"],
                "recoveries": nas["total_rto_recoveries"],
            },
            "budgets": run["proxy"]["header_to_drain_ns"],
        }
    return out


@dataclass(frozen=True)
class Burst:
    # Each tuple is (absent full segments, following survivors) in wire order.
    spans: tuple
    feedback: str = "prompt"

    def __post_init__(self):
        check(
            self.feedback in ("prompt", "held", "lost")
            and self.spans
            and all(n > 0 and m >= 0 for n, m in self.spans)
            and sum(n + m for n, m in self.spans) < (MIB + 136) // MSS,
            "burst",
        )

    def events(self, threshold, *, drop_last_copy=False):
        # The same cumulative hole stays open until repair. No earlier release.
        slot = 0
        beyond = []
        missing = []
        for n, m in self.spans:
            missing.extend(range(slot + 1, slot + n + 1))
            slot += n
            for _ in range(m):
                slot += 1
                beyond.append(slot)
        # Receive in order of emission, then replace absent originals in order.
        seen = set()
        edge = 0
        ooo = 0
        repairs = missing[:-1] if drop_last_copy else missing
        for seq in beyond + repairs:
            ooo += int(seq > edge + 1)
            seen.add(seq)
            while edge + 1 in seen:
                edge += 1
        if drop_last_copy:
            check(edge + 1 == missing[-1] and edge < slot, "last repair still pending")
        else:
            check(edge == slot, "closure")
        check(ooo == len(beyond), "out of order")
        timeout = self.feedback != "prompt" or len(beyond) < threshold
        return {
            "flight": slot,
            "runs": len(self.spans),
            "missing": len(missing),
            "ooo": ooo,
            "remaining": slot - len(seen),
            "timeout": timeout,
            "signal_slot": None if timeout else beyond[threshold - 1],
            "lost_ack": len(beyond) if self.feedback == "lost" else 0,
        }


def plans():
    singleton = Burst(((1, 0),))
    for mode in ("prompt", "held", "lost"):
        yield "single_" + mode, [Burst(((526, 35),), mode)]
    yield "one_plus_one", [Burst(((525, 35),)), singleton]
    for width in (35, 5, 1):
        yield (
            f"groups15_{width}",
            [Burst(((15, 1),) * width)] * (35 // width) + [singleton],
        )
    yield "uneven", [Burst(((14, 1), (16, 1)) * 17 + ((15, 1),)), singleton]
    for k in (2, 4, 8):
        yield (
            f"balanced_{k}",
            [
                Burst(
                    (
                        (
                            526 // k + int(i < 526 % k),
                            35 // (k - 1) + int(i < 35 % (k - 1)) if i < k - 1 else 0,
                        ),
                    )
                )
                for i in range(k)
            ],
        )


def counts(events, late=False):
    repeated = sum(e["missing"] for e in events)
    absent = 0 if late else repeated
    expired = sum(e["timeout"] for e in events)
    return {
        "data_gap": absent,
        "forward_gap": absent,
        "reverse_gap": sum(e["lost_ack"] for e in events),
        "retrans": repeated,
        "retrans_B": repeated * MSS,
        "ooo": sum(e["ooo"] for e in events),
        "dsack": repeated - absent,
        "timeouts": expired,
        "recoveries": expired,
    }


@lru_cache(maxsize=4096)
def restart(n, delay, cap):
    """ACK i both frees one slot and grants one more until cap. Ordered ACKs."""
    ack = [0]
    end = 0
    peak = 0
    done = 0
    for j in range(1, n + 1):
        start = max(end, ack[max(j // 2, j - cap)])
        while done + 1 < len(ack) and ack[done + 1] <= start:
            done += 1
        peak = max(peak, j - done)
        end = start + WIRE
        ack.append(end + delay)
    return end, ack[-1], peak


def phase_ok(duration, reported):
    # floor(t_end / ms) - floor(t_start / ms), unknown phase.
    return abs(duration - reported * MS) < MS


def place(times, budgets):
    # A threshold graph. Match the longest episode first to the longest window.
    ordered = sorted(enumerate(budgets, 1), key=lambda p: -p[1])
    indices = sorted(range(len(times)), key=lambda i: -times[i])
    if len(ordered) < len(indices) or any(
        times[i] > b for i, (_, b) in zip(indices, ordered)
    ):
        return None
    result = [0] * len(indices)
    for i, (j, _) in zip(indices, ordered):
        result[i] = j
    return result


def sweep(events, sample, *, retry=False):
    (timer,) = [e for e in events if e["timeout"]]
    grid = {}
    for expiry in TIMERS:
        scores = Counter()
        accepted = {}
        for us, cap, tick in product(DELAYS, CAPS, FINAL):
            delay = us * 1000
            end, ack, peak = restart(timer["missing"], delay, cap)
            recovery = ack + tick * MS
            scores["examined"] += 1
            if not phase_ok(recovery, sample["rto_time_ms"]):
                scores["clock_rejected"] += 1
                continue
            # Fast idealisation: after receipt of the complete scoreboard all
            # missing data are immediately eligible. The final ACK is off-path.
            times = [
                expiry * MS + end
                if e["timeout"]
                else (e["flight"] + e["missing"]) * WIRE + delay
                for e in events
            ]
            if retry:
                # The last fast repair is itself lost. The last cumulative ACK
                # restarts the timer. Charge one more return delay conservatively.
                times = [sum(times) + delay]
            allocation = place(times, sample["budgets"])
            if allocation is None:
                scores["proxy_rejected"] += 1
                continue
            scores["compatible"] += 1
            key = str(tick)
            if key not in accepted:
                accepted[key] = {
                    "delay_us": us,
                    "cap": cap,
                    "peak": peak,
                    "recovery_ns": recovery,
                    "proxy_min_ns": times,
                    "example_reads": allocation,
                }
        grid[str(expiry)] = {"scores": dict(scores), "first_by_final_ms": accepted}
    return grid


def report():
    sources = source()
    observed = sources[B2]
    models = {}
    for key, bursts in plans():
        for threshold in (3, 1) if key == "groups15_1" else (3,):
            events = [b.events(threshold) for b in bursts]
            label = key + ("_low" if threshold == 1 else "")
            projected = counts(events)
            failed = [k for k, v in projected.items() if observed["target"][k] != v]
            peak = max(e["flight"] for e in events)
            models[label] = {
                "threshold": threshold,
                "events": events,
                "projected": projected,
                "failed": failed,
                "min_flight": peak,
                "min_wnd_B": peak * MSS,
                "grid": {} if failed else sweep(events, observed),
            }
    # Post-plan challenge. Last of 525 copies lost, then repaired by RTO.
    first = Burst(((15, 1),) * 35).events(3, drop_last_copy=True)
    again = Burst(((first["remaining"], 0),)).events(3)
    retry_events = [first, again]
    check(again["remaining"] == 0 and again["timeout"], "retry closure")
    retry = {
        "events": retry_events,
        "initial_missing": first["missing"],
        "lost_repairs": first["remaining"],
        "min_flight": first["flight"],
        "projected": counts(retry_events),
        "grid": sweep(retry_events, observed, retry=True),
    }
    for sample in sources.values():
        limits = sample.pop("budgets")
        sample["two_largest_proxy_ns"] = sorted(limits, reverse=True)[:2]
        sample["timer_windows"] = {
            str(t): [i for i, v in enumerate(limits, 1) if v >= t * MS] for t in TIMERS
        }
    return {
        "plan_sha256": PLAN,
        "fit_allowed": False,
        "sources": sources,
        "clean": counts([]),
        "originals_return": counts(models["single_held"]["events"], True),
        "unit15_B": 15 * MSS,
        "models": models,
        "same_read_retry": retry,
    }
