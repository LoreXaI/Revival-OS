# SPDX-License-Identifier: GPL-3.0-or-later
"""F5 TCP predictions, per-port queue sensitivity and independent RX evidence.

No endpoint access. The executable branch uses the existing SIM-05 clock,
Orion, C2 poll steps and shared DMA bus. No timing is learned from a receipt.
"""
import json
from collections import Counter
from dataclasses import asdict, replace
from functools import partial
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

from .. import geometry, gro, ports, segmentation, txcost
from ..analysis import MIB, require

WRITE = segmentation.BURST
MSS = segmentation.BASE.mss_B
HORIZON_NS = 125_000_000
BASE = replace(segmentation.BASE, name="F5 nominal")
CAP = 16
INPUT = {
    "hw1": "45ae3408e0344be895d84d38e55a6e1a07ae7737c0c02ca845c1b2bfea0f7101",
    "arm926": "67135a6337db6e7149c74b97139540366ec0663e3e65512850900e58d3f87f4d",
    "h3": "494bb71f53cbad68e2cc6a5f2d467eded71a8eb04c8e7339d92a5827141a91bd",
}


class _Port(ports._Port):
    """Charge one fixed consumer cost per group. All DMA and refill stay per frame."""

    def retire_poll(self):
        if self.direction != "rx":
            return super().retire_poll()
        d = self.decisions[-1]["delta"]
        self.tx_used -= d["tx"]
        require(self.tx_used >= 0, "ACK retirement")
        self.pump()
        # The existing peer serializes whole writes. A short tail ends a write
        # even when two streams release at exactly the same timestamp.
        chunk = []
        for i in range(d["rx"]):
            frame = self.rx_pending.popleft()
            chunk.append(frame)
            if (len(chunk) == self.cap or frame[0] < MSS or i + 1 == d["rx"]):
                size = sum(f[0] for f in chunk)
                cost = self.p.socket_ns_skb + self.p.app_ns_B * size
                self.groups[len(chunk)] += 1
                self.task("consume", cost, partial(self.consume, chunk))
                chunk = []

    def consume(self, frames):
        for frame in frames:
            self.deliver(frame)


def simulate(direction, layout, *, cap=CAP, phase=False, rate=4, profile=BASE):
    """Open loop. One or two sockets. Rate is aggregate, not per port."""
    require(direction in ("rx", "tx") and layout in ("single", "pair", "dual"),
            "unknown flow")
    require(type(cap) is int and 1 <= cap <= 64 and type(phase) is bool,
            "invalid aggregation or release phase")
    require(type(profile.ack_every) is int and profile.ack_every > 0 and
            type(profile.skb_segments) is int and 0 < profile.skb_segments <= 100,
            "ACK or TSO width")
    require(profile.burst_B == WRITE and profile.mss_B == MSS and WRITE % MSS
            and profile.jitter_ns == profile.phase_ppm == 0, "fixed burst geometry")
    sockets = 1 if layout == "single" else 2
    require(type(rate) is int and rate in (4, 8, 16, 32, 64, 128), "aggregate offer")
    bursts, rem = divmod(HORIZON_NS * rate * MIB, ports.SECOND * WRITE * sockets)
    require(not rem and bursts > 0, "whole periods")
    clock = ports.Timeline()
    clock.memory = ports.Memory(clock, profile.bus_MiB_s)
    clock.storage = SimpleNamespace(queues=(), media_active=0)
    bank = ports._Bank(clock, profile)
    nports = 2 if layout == "dual" else 1
    devices = {}
    for i in range(nports):
        name = f"GE{i}"
        dev = _Port(bank, name, direction, rate // nports, profile)
        dev.cap, dev.groups = cap, Counter()
        devices[name] = dev
    for i in range(sockets):
        offset = int(phase and i)
        offer = devices[f"GE{i % nports}"].offer
        for j in range(bursts):
            ns = (2*j + offset) * HORIZON_NS // (2*bursts)
            clock.at(ns, "release", partial(offer, WRITE))
    clock.snapshot = lambda: {k: v.snapshot_port() for k, v in devices.items()}
    clock.pending_detail = lambda: dict(ports=clock.snapshot())
    clock.run(HORIZON_NS)
    require(not (bank.active or bank.pending or bank.busy or bank.raw or bank.visible),
            "IRQ not drained")
    observed = clock.pending_at_end["ports"]
    rows = {}
    for name, dev in devices.items():
        end = dev.result(observed[name])["drained"]
        require(end["delivered_B"] + end["lost_B"] == HORIZON_NS * rate * MIB //
                (nports * ports.SECOND), "payload accounting")
        if direction == "rx":
            require(sum(k*v for k, v in dev.groups.items()) == end["rx_desc"], "RX groups")
        counts = {k: end[k] for k in (
            "segments", "delivered_B", "lost_B", "rx_drops", "acks", "irq", "polls",
            "rearms", "tx_desc", "rx_desc", "tx_skb", "tso_segments", "tx_peak_desc",
            "rx_peak_desc", "backlog_peak_skb", "stops", "poll_p95_ns", "data_p95_ns")}
        repoll = [e["delta"] for e in dev.decisions if e["delta"]["returned"] == 64]
        rows[name] = dict(counts, repoll=len(repoll),
                          repoll_rx64=sum(d["rx"] == 64 for d in repoll),
                          refill_calls=sum(s["delta"]["refill_calls"] for s in dev.decisions),
                          refill_ok=dev.stats["refill_success"],
                          rx_group_sizes={str(k): v for k, v in sorted(dev.groups.items())},
                          rx_groups=sum(dev.groups.values()) if direction == "rx" else None,
                          backlog_at_horizon_B=observed[name]["backlog_B"],
                          crosses_H3_stop=end["tx_peak_desc"] >= segmentation.STOP)
    total = clock.snapshot_times()
    bus = clock.memory.summary()
    require(bus["busy_ns"] == total["dma_ns"] and
            total["cpu_busy_ns"] + total["cpu_idle_ns"] == clock.now, "shared timeline")
    return dict(direction=direction, layout=layout, rate_MiB_s=rate,
                phase="half" if phase else "aligned", gro_cap=cap if direction == "rx" else None,
                horizon_ns=HORIZON_NS, drain_ns=clock.now-HORIZON_NS, ports=rows,
                cpu_busy_in_horizon_ns=clock.observed["cpu_busy_ns"],
                cpu_drained_ns=total["cpu_busy_ns"], context_ns=total["cpu_by_context_ns"],
                cpu_queue_integral_ns=clock.cpu_wait_integral, dma_ns=bus["busy_ns"],
                cpu_dma_overlap_ns=total["cpu_dma_overlap_ns"], dma_wait_ns=bus["wait_ns"])


def _case(direction, layout):
    sockets = 1 if layout == "single" else 2
    rate, mib = 4 // sockets, 32 // sockets
    plan = geometry.predict("64", rate, mib, MSS)
    writes = sockets * plan["releases"]
    frames = writes * plan["per_write"]["segments"]
    forecasts = {}
    for label, width in (("stack", 1), ("driver8", 8), ("driver32", 32)):
        if direction == "rx" and label != "driver8":
            continue
        model = replace(BASE, skb_segments=width)
        for half in ([False, True] if sockets == 2 else [False]):
            name = (label if direction == "tx" else "poll16") + ("_half" if half else "")
            w = simulate(direction, layout, profile=model, phase=half)["ports"]["GE0"]
            scale, rem = divmod(frames, w["segments"])
            require(not (rem or w["lost_B"] or w["rx_drops"] or w["crosses_H3_stop"]),
                    "invalid repeated period")
            keys = ("polls", "irq", "repoll", "tx_desc", "rx_desc", "tx_skb", "tso_segments")
            predicted = {k: scale * w[k] for k in keys}
            if direction == "tx":
                predicted_layout = txcost.layout("stack" if width == 1 else "driver", frames)
                require(predicted["tx_desc"] == predicted_layout["descriptors"], "TX balance")
            else:
                predicted["data_groups"] = scale * w["rx_groups"]
                predicted["segments_per_group"] = frames / predicted["data_groups"]
            forecasts[name] = predicted
    return dict(direction=direction, layout=layout, sockets=sockets,
                per_socket_MiB=mib, per_socket_MiB_s=rate, writes=writes,
                continuous_segments=sockets * geometry.hypothesis(mib*MIB, MSS)["segments"],
                burst_segments=frames, predictions=forecasts)


def forecast():
    """Pure forward predictions, independent of all observed inputs."""
    return dict(schema="eth06-tcp-f5-84-v1", source_kind="simulated", fit_allowed=False,
                interface="GE0", mtu_B=1500, mss_B=MSS, write_B=WRITE, duration_nominal_s=8,
                profile=asdict(BASE), period_model_ns=HORIZON_NS,
                cases=[_case(d, k) for d in ("tx", "rx") for k in ("single", "pair")],
                hypotheses=[
                    "Repeat drained periods. Pair releases aligned or offset by half a period.",
                    "IPv4 TCP. Each write ends in a short segment. No losses, retries or competing traffic.",
                    "TX stack presents one linear skb per frame. Driver groups cap at 8 or 32, one data descriptor plus one header per segment.",
                    "RX groups end at 16 segments, a short tail or poll exit. One fixed socket charge per group.",
                    "ACK trigger per two segments and write tail. ACKs do not pace the sender."],
                evaluation=[
                    "Require matching geometry, native H3 policy, full byte verification, receiver and sender counters, guard and return.",
                    "Score burst and continuous against sender data_segs_out minus total_retrans. Keep retransmissions separately.",
                    "Compare per-bank T0 IRQ, polls, repoll, tx_desc and rx_desc against named totals. Report prediction minus actual and divide by actual when nonzero.",
                    "Compare TX tx_skb with xmit-busy-drop, tso_segments with segments. RX IPv4 ratio tests the group hypothesis only on clean scoped edges.",
                    "Compare pair minus single at fixed dose. Keep both phase predictions and background traffic. No phase selection after measurement."],
                exclusions=["incomplete coverage", "changed MSS at edges", "forced reclaim", "unmatched port or boot"],
                unknown=["physical cost", "GRO distribution and flush reason", "ACK timing", "fragmentation", "loss cause"])


def _sources(root):
    """Recompute every eligible ratio from the original edges, never pool estimands."""
    samples = {}
    for family, pin in INPUT.items():
        raw = (root / "gro-v1" / (family + ".json")).read_bytes()
        require(sha256(raw).hexdigest() == pin, "GRO evidence drift: " + family)
        samples[family] = json.loads(raw)
    observed = {}
    for family in ("arm926", "hw1"):
        rows = []
        for s in samples[family]:
            result = gro.ipv4(s["before"], s["after"])
            require(result == s["result"], "IPv4 replay")
            row = dict(weighted_ipv4=result["weighted_ipv4"],
                       incoming_skb=result["delta"]["InReceives"],
                       segments_per_ipv4_skb=result["segments_per_ipv4_skb"])
            if family == "arm926":
                require(s["wire_ipv4"] == row["weighted_ipv4"], "guest frame balance")
                row.update(session=s["session"], order=s["order"], gro=s["gro"])
            else:
                row.update(session=s["id"], streams=s["streams"],
                           data_direction="rx" if "PC-NAS" in s["id"] else "tx",
                           rx_discard=s["after"]["mib.rx_discard"]-s["before"]["mib.rx_discard"])
            rows.append(row)
        observed[family] = rows
    observed["h3"] = []
    for s in samples["h3"]:
        result = gro.proxy(s["flows"])
        require(result == s["proxy"] and s["session"] != "dual-83g", "H3 provenance")
        observed["h3"].append(dict(result, session=s["session"],
                                   ports=[f["port"] for f in s["flows"]],
                                   per_flow_B=s["bytes_per_port"],
                                   per_flow_MiB_s=s["offer_MiB_s"] or None))
    return dict(sha256=dict(INPUT), evidence="gro-v1", windows=observed,
                use="Replay only, no calibration or validation of future windows.",
                hw1="Physical 1.0-rc7 IPv4 namespace, including omitted warm-up and other traffic.",
                arm926="Guest 8139cp frame cross-check, not a Marvell timing reference.",
                h3="Physical TCP data segments / shared softnet passes, not the IPv4 ratio.")


def report(root):
    """All scenarios use the same clock, including the two simultaneous ports."""
    controls = [
        ("reference", {}, {}),
        ("offset", {"phase": True}, {}),
        ("driver_low", {}, {"driver": "low"}),
        ("driver_high", {}, {"driver": "high"}),
        ("ack8", {}, {"ack_every": 8}),
        ("gro1", {"cap": 1}, {}),
        ("gro32", {"cap": 32}, {}),
        ("tx32", {}, {"skb_segments": 32}),
    ]
    cases = []
    for direction in ("rx", "tx"):
        for layout in ("single", "pair", "dual"):
            for name, options, changes in controls:
                if ((name == "offset" and layout == "single") or
                    (name.startswith("gro") and direction != "rx") or
                    (name == "tx32" and direction != "tx")):
                    continue
                case = simulate(direction, layout, profile=replace(BASE, **changes), **options)
                cases.append(dict(case, variant=name, changes=changes))
        # A contention stress at fixed offer, never interpreted as an unpaced link.
        for price in ("mid", "high"):
            cases.append(dict(simulate(direction, "dual", rate=128,
                                       profile=replace(BASE, driver=price)),
                              variant="stress_" + price, changes={"driver": price}))
    return dict(schema="eth06-f5-84-network-v1", fit_allowed=False, promotion=False,
                predictions=forecast(), sources=_sources(Path(root)), sensitivity=cases,
                driver_ns=ports.configuration()["synthetic_driver_ns"],
                budgets=dict(tx_credit=64, rx_poll=64, refill=64, turn=16, rx_ring=128),
                units=dict(rate_MiB_s="aggregate", phase="relative socket release",
                           layout="single GE0, pair GE0, dual GE0+GE1",
                           cpu_queue_integral_ns="integral of queued jobs over time",
                           irq="MAC interrupt entries by port",
                           data_p95_ns="release to wire TX or consume RX including drain"),
                limitations=[
                    "Shared one-core CPU and FIFO bus overlap. Drained totals include work after the horizon.",
                    "One queue per port. Coincident offers use fixed order. RX peer writes serialize without interleaving.",
                    "All descriptors and refills are charged before grouping. Consumer batching is synthetic, not a Linux GRO replay.",
                    "No TCP feedback or recovery, router, background load or contention outside this model.",
                    "The queue stops only on insufficient space. Exclude timing if crosses_H3_stop or any loss.",
                    "Never extrapolate stress results to sustainable throughput or IRQ safety."],
                historical_only=dict(
                    commit="29214f170259a58575da8ffac3a038b355db3cd1",
                    docs=["tools/kirkwood-sim/mem01/R1.md", "tools/kirkwood-sim/mem01/driver/README.md"],
                    R1="H plus NAPI allocation under context guards. Mapping and refill remain.",
                    R1B="Context test outside the loop. 7*n-13 instruction words saved vs R1 for n ordinary successful refills, not cycles.",
                    R2="Whole pages and Page Pool recycling per queue. Reuse and cache maintenance unknown.",
                    enabled=False))
