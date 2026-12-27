# SPDX-License-Identifier: GPL-3.0-or-later
"""F6. Matched synthetic NAPI contrasts. No live endpoint or coefficient fit.

From qk01: python3 -B -m eth06.f6_napi
"""
from collections import Counter
from dataclasses import replace
from functools import partial
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace

from . import ports, segmentation
from .analysis import MIB, require
from .f5_84 import core, ethernet as f5

ROOT = Path(__file__).resolve().parents[4] / "wiki/docs/testing/evidence/eth06"
F1 = "cfdde01607542340cacc4f2cb79e497035afc1b083230436b8dd4cf158400cac"
# Only one change per contrast. Keep separate C2 refill credit at 64.
POLICIES = {
    "H3": (64, 64, 250),
    "tx32": (32, 64, 250),
    "rx32": (64, 32, 250),
    "rx48": (64, 48, 250),
    "timer125": (64, 64, 125),
    "timer500": (64, 64, 500),
}
WRITE = f5.WRITE
BURSTS = 8


class _Port(f5._Port):
    def poll(self):
        # Timed.poll forwards this dict once per poll to devices.timed_mac.
        # Only supply the caller weight. Do not inject a mapping or OOM fault.
        require(self.first_fault is None, "unexpected poll options")
        self.first_fault = {"budget": self.weight}
        return super().poll()


def trial(direction, layout, rate, policy="H3", *, driver="mid", offset=False,
          tso=8, gro=16, ack=2, probe_ns=0, masked_ns=0):
    """Fixed byte dose. Pair is two sockets on GE0, dual is one per port."""
    require(direction in ("tx", "rx") and layout in ("single", "pair", "dual"),
            "traffic")
    require(policy in POLICIES and rate in (4, 64, 128) and
            driver in ("low", "mid", "high") and tso in (8, 32) and
            gro in (1, 16, 32) and ack in (2, 8), "scenario")
    require(type(offset) is bool and all(type(v) is int and v >= 0
            for v in (probe_ns, masked_ns)), "timing")
    tx, rx, usec = POLICIES[policy]
    prof = replace(f5.BASE, driver=driver, rx_us=usec, skb_segments=tso, ack_every=ack)
    clock = ports.Timeline()
    clock.memory = ports.Memory(clock, prof.bus_MiB_s)
    clock.storage = SimpleNamespace(queues=(), media_active=0)
    bank = ports._Bank(clock, prof)
    n = 2 if layout == "dual" else 1
    sockets = 1 if layout == "single" else 2
    horizon = BURSTS * WRITE * ports.SECOND // (rate*MIB)
    devs = {}
    for i in range(n):
        name = f"GE{i}"
        dev = _Port(bank, name, direction, rate//n, prof)
        dev.mac.tx_credit, dev.weight, dev.probe = tx, rx, probe_ns
        dev.cap, dev.groups = gro, Counter()
        devs[name] = dev
    # Deliberately separate CPU blocking from probe service. DMA remains live.
    if masked_ns:
        clock.submit("hold", "task", lambda: ports.Slice(masked_ns, masked_ns, lambda: None))
    for i in range(sockets):
        for j in range(BURSTS//sockets):
            ns = (2*j + int(offset and i))*horizon*sockets//(2*BURSTS)
            clock.at(ns, "release", partial(devs[f"GE{i%n}"].offer, WRITE))
    clock.snapshot = lambda: {k: v.snapshot_port() for k, v in devs.items()}
    clock.pending_detail = lambda: dict(ports=clock.snapshot())
    clock.run(horizon)
    require(not (bank.active or bank.pending or bank.busy or bank.raw or bank.visible),
            "unclosed IRQ")
    rows = []
    for name, dev in devs.items():
        obs = clock.pending_at_end["ports"][name]
        end = dev.result(obs)["drained"]
        require(end["delivered_B"]+end["lost_B"] == BURSTS*WRITE//n, "bytes")
        ds = [x["delta"] for x in dev.decisions]
        require(all(d["rx"] <= rx and d["tx"] <= tx and d["attempts"] <= 64
                    for d in ds), "credit exceeded")
        if direction == "rx":
            require(sum(k*v for k,v in dev.groups.items()) == end["rx_desc"], "group loss")
        rows.append(dict(irq=end["irq"], polls=len(ds),
                         repoll=sum(d["returned"] == rx for d in ds),
                         rx_full=sum(d["rx"] == rx for d in ds),
                         tx_full=sum(d["tx"] == tx for d in ds),
                         refill_full=sum(d["attempts"] == 64 for d in ds),
                         rx_peak=end["rx_peak_desc"], tx_peak=end["tx_peak_desc"],
                         rx_desc=end["rx_desc"], tx_desc=end["tx_desc"],
                         pending_B=obs["backlog_B"], drops=end["rx_drops"],
                         latency_p95_ns=end["data_p95_ns"], poll_p95_ns=end["poll_p95_ns"]))
    total = clock.snapshot_times()
    require(clock.memory.summary()["busy_ns"] == total["dma_ns"], "bus")
    cpu = total["cpu_busy_ns"]
    by = total["cpu_by_context_ns"]
    observer = 2*probe_ns*sum(p["polls"] for p in rows)
    require(observer <= by["napi"] and masked_ns <= by["task"], "CPU accounting")
    return dict(ports=rows, horizon_ns=horizon, drain_ns=clock.now-horizon,
                cpu_busy_ns=cpu, network_ns=cpu-observer-masked_ns,
                probe_ns=observer, hold_ns=masked_ns, irq_ns=by["irq"],
                napi_ex_probe_ns=by["napi"]-observer, task_ex_hold_ns=by["task"]-masked_ns,
                cpu_dma_overlap_ns=total["cpu_dma_overlap_ns"], dma_ns=total["dma_ns"],
                queue_integral_ns=clock.cpu_wait_integral,
                valid=all(not p["drops"] and p["tx_peak"] < segmentation.STOP for p in rows))


def cases():
    for direction in ("tx", "rx"):
        for layout in ("single", "pair", "dual"):
            for rate in (4, 64):
                yield dict(direction=direction, layout=layout, rate=rate)
        for layout in ("pair", "dual"):
            yield dict(direction=direction, layout=layout, rate=64, offset=True)
        for options in (dict(driver="low"), dict(driver="high"), dict(ack=8),
                        dict(probe_ns=2500), dict(masked_ns=1_000_000)):
            yield dict(direction=direction, layout="dual", rate=128, **options)
        for options in ([dict(tso=32)] if direction == "tx" else
                        [dict(gro=1), dict(gro=32), dict(masked_ns=1_000_000)]):
            yield dict(direction=direction, layout="single", rate=64, **options)


def _compare(reference, case):
    def worst(x):
        return max(p["latency_p95_ns"] for p in x["ports"])
    if not (case["valid"] and reference["valid"]):
        return "excluded"
    dc = case["network_ns"] - reference["network_ns"]
    dt = worst(case) - worst(reference)
    if dc == dt == 0:
        return "tie"
    if dc <= 0 and dt <= 0:
        return "dominates"
    return "dominated" if dc >= 0 and dt >= 0 else "tradeoff"


def _development(rows):
    # Reuse F5 controls on development blocks only. CPU and IRQ have different
    # acquisition boundaries. Report the CPU gap without pricing unobserved work.
    raw = (ROOT / "repeats-v1/blocks.json").read_bytes()
    require(sha256(raw).hexdigest() == F1, "development data drift")
    h3 = (ROOT / "gro-v1/h3.json").read_bytes()
    require(sha256(h3).hexdigest() == f5.INPUT["h3"], "GRO data drift")
    controls = core.controls(json.loads(raw), json.loads(h3))
    out = {}
    for key, metrics in controls.items():
        d, layout = key.split("-")
        base = next(row["results"]["H3"] for row in rows
                    if row["case"] == dict(direction=d, layout=layout, rate=4))
        require(base["valid"], "baseline")
        unit = BURSTS*WRITE/MIB
        pred = base["ports"][0]["irq"]/unit
        irq = metrics["irq_mib"]
        err = [pred-x for x in irq["observed"]]
        out[key] = dict(predicted_irq_mib=pred, error_irq_mib=err,
                        mae_irq_mib=sum(map(abs,err))/len(err),
                        best_control_mae_irq_mib=min(irq["loo_mae"]),
                        loo_mae_own_pooled_irq_mib=irq["loo_mae"],
                        model_network_ms_mib=base["network_ns"]/unit/1e6,
                        historical_busy_ms_mib=metrics["busy_ms_mib"]["observed"])
    return out


def run():
    rows = [dict(case=s, results={k: trial(**s, policy=k) for k in POLICIES}) for s in cases()]
    contrasts = {}
    for name in POLICIES:
        if name != "H3":
            contrasts[name] = dict(Counter(_compare(r["results"]["H3"], r["results"][name])
                                           for r in rows))
    return dict(schema="eth06-f6-napi-v1", source_kind="simulation", fit_allowed=False,
                promotion=False, policies={k:list(v) for k,v in POLICIES.items()},
                policy_order=["tx_credit","rx_budget","rx_timer_us"], refill=64,
                dose_B=BURSTS*WRITE, write_B=WRITE, mss_B=f5.MSS, cases=rows,
                comparison=contrasts, development=_development(rows),
                development_sha256=F1, controls="Four development blocks. Median by arm and pooled, leaving one block out. No reserve or validation use.",
                metric="Pareto of drained CPU excluding direct monitor/hold time and worst-port p95 segment delivery from release. Equal or lower on both, strictly lower on one. No weighting or selection.",
                limits=[
                    "Short open loop RAM offers at aggregate MiB/s. No pacing by ACK, TCP loss recovery, management or background services.",
                    "CPU assumptions inherited from F5. Historical busy ticks include supervision, never subtracted or used as model service costs.",
                    "Aligned socket releases unless offset half a period. No interleaving within a peer write. Port list follows GE0 then GE1.",
                    "GRO cap 16 by default, close on short segment or poll exit. TX cap 8 by default. ACK every two segments and write tail.",
                    "Hold models one masked interval at start. Probe charges both poll edges. Synthetic timing changes can persist after subtracting their direct CPU cost.",
                    "Repoll means full return, not necessarily RX exhaustion. Credit hits overlap. Timer batches are a model of delivery, not MAC timestamps.",
                    "Peak descriptors at H3 stop threshold or dropped packets exclude a timing comparison. No measured latency or throughput ranking."])


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True, allow_nan=False, separators=(",", ":")))
