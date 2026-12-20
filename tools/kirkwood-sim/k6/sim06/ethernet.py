# SPDX-License-Identifier: GPL-3.0-or-later
"""Move the MAIN observation within the charged collect cost, without editing K5."""
from types import FunctionType

from core.lab import percentile
from core.timed import Timed
from dataset.rules import digest, check
from devices import timed_mac
from profiles.sim05 import phase_case

SEEDS = (601, 607, 613)
PHASES = (320000, 400000, 402000)
POSITIONS = (0, 50, 100)
STAGES = ("r4", "c1", "c2")


def bind(fn, name, replacement):
    """Use a private globals mapping for a single frozen K5 function."""
    check(name in fn.__code__.co_names, "SIM-05 call site changed")
    result = FunctionType(fn.__code__, {**fn.__globals__, name:replacement},
                          fn.__name__, fn.__defaults__, fn.__closure__)
    result.__kwdefaults__ = fn.__kwdefaults__
    return result


def collect(mac, delta):
    yield "before_main", 1
    return (yield from timed_mac._collect(mac, delta))


# All other scheduling, TX/RX work and register operations stay in the K5 code.
shifted_steps = bind(timed_mac.poll_steps, "_collect", collect)


class TimedMain(Timed):
    poll = bind(Timed.poll, "poll_steps", shifted_steps)

    def __init__(self, *args, main_pct=0, **kwargs):
        super().__init__(*args, **kwargs)
        check(type(main_pct) is int and 0 <= main_pct <= 100, "MAIN position")
        pre = self.cost["collect"] * main_pct // 100
        self.cost["before_main"] = pre
        self.cost["collect"] -= pre


def compact(trace):
    for e in trace:
        d = e["detail"]
        if e["time_ns"] > 600000:
            break
        if not (e["action"] in ("tx","sata","line.9","line.11","mask.visible","tx.timer") or
                e["reason"] in ("preempt","resume") or d.get("phase") in
                ("read_main","read_ext","update_work","complete_request","complete_accept",
                 "complete_missed","write_mask","exit")):
            continue
        yield dict(event=e["event_id"],time_ns=e["time_ns"], action=e["action"],
                   reason=e["reason"], detail=d,
                   **{k:e["after"][k] for k in ("mac_masked","raw_tx","requested","posted","visible",
                                                 "irq_off","cpu")})


def replay(stage, seed, phase_ns, main_pct, mask_pct, trace=False):
    case = phase_case(phase_ns, seed, "high")
    m = TimedMain(stage, profile="high", trace=trace, main_pct=main_pct,
                  mask_pct=mask_pct).run(case.events, case.horizon)
    s = m.stats
    pair = digest(["edge-light", seed, phase_ns, main_pct, mask_pct, "high", case.events])
    decisions = [d for d in m.decisions if d["end_ns"] is not None]
    for d in decisions:
        check(d["cpu_ns"] + d["irq_ns"] == d["end_ns"] - d["time_ns"], "poll overlap")
    waits = [end-ready-used for name,ready,end,used in m.clock.jobs if name=="producer"]
    row = dict(source_kind="simulated", run_id=digest([pair,stage]), pair_id=pair,
               trace_hash=digest(case.events), seed=seed, phase_ns=phase_ns, profile="high",
               main_pct=main_pct, mask_pct=mask_pct, stage=stage, status=m.status,
               tx_credit=64 if stage!="r4" else None, rx_budget=64,
               duration_ns=case.horizon, cpu_ns=m.clock.now-m.clock.totals["idle"],
               app_wait_p95_ns=percentile(waits), tx_p95_ns=percentile(m.delays["tx"]),
               rx_p95_ns=percentile(m.delays["rx"]), sata_p95_ns=percentile(m.delays["sata"]),
               overlap_irq_ns=sum(d["irq_ns"] for d in decisions),
               **{k:s[k] for k in ("offered_tx","offered_rx","tx_descriptors","rx_processed",
                  "drops","pending_tx","pending_rx","polls","irq_eth","irq_sata","sata_done")})
    row["missing_reason"] = {k:("shared budget" if k=="tx_credit" else "not completed")
                             for k,v in row.items() if v is None}
    return row, list(compact(m.clock.trace)) if trace else []


def matrix():
    for seed in SEEDS:
        for phase in PHASES:
            for main in POSITIONS:
                for mask in POSITIONS:
                    for stage in STAGES:
                        capture = seed==SEEDS[0] and main==0 and mask==50 and stage=="c2"
                        yield replay(stage,seed,phase,main,mask,capture)
