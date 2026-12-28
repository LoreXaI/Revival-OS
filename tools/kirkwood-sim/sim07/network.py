# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-07 service demands, in microseconds. See NETWORK.md for scope and exclusions."""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path

from qk01.mem03.socket.utility import lots

MIB = 1 << 20
WRITE = 64 << 10
MSS = 1448
ROOT = Path(__file__).resolve().parents[3] / "wiki/docs/testing/evidence/eth06"
PINS = {
    "freeze-89-v1/calibration": "8b1895d5659f2761e2e8a82517d7d593694b9c980b88b7b4be821528e32b5e98",
    "f5-84-v1/network": "9ac22b45a94381a9e07104f1455149f8038fc442775d456fa6aa3cd698511513",
    "turn84-v1/plateau-84a": "8c4850469e741d21153e5bb8f485e41840cfc709a7f7664f181730ec1e6bf065",
    "live-92-v1/physical": "f7f065c93b8b6a8dbe2ff56ee8db6322b18c49e921edda8b70bd37c1200dde99",
}
# Scenario assumptions, never regressed against the historical controls.
# Recommended publication bytes, worker us/MiB, fixed off-core wait us/call.
PROFILE = {
    "smb1": (MIB, 38000, 250),
    "smb8": (8*MIB, 38000, 250),
    "https": (16384, 6*MIB/1000, 20),
    "nfs": (WRITE, 2*MIB/1000, 20),
    "tx": (WRITE, 4000, 0),
    "rx": (WRITE, 12000, 0),
}
# Driver price table, worker multiplier, autonomous CESA ns/input byte.
VARIANTS = {"low": ("low", .75, 8), "base": ("mid", 1, 14), "high": ("high", 1.25, 20)}


def _read(name):
    raw = (ROOT / (name + ".json")).read_bytes()
    if sha256(raw).hexdigest() != PINS[name]:
        raise ValueError("SIM-07 input changed: " + name)
    return json.loads(raw)


@lru_cache(maxsize=1)
def _development():
    cal = _read("freeze-89-v1/calibration")
    if cal["fit_allowed"] is not True or cal["independent"] is not False:
        raise ValueError("expected F6 development derivative")
    anchors = {r["case"][:2]: r for r in cal["on"] if r["index"] in (2, 6)}
    return anchors, _read("f5-84-v1/network")["driver_ns"]


@dataclass(frozen=True)
class Cost:
    port: str
    direction: str
    batch_bytes: int
    segments: int
    acks: int
    irqs: int
    polls: int
    worker_us: float
    tcp_us: float
    irq_us: float
    napi_us: float
    wait_us: float
    link_us: float
    ack_link_us: float
    cesa_us: float
    cesa_ops: int

    @property
    def network_us(self):
        return self.tcp_us + self.irq_us + self.napi_us


def _ceil(n, k):
    return (n+k-1)//k


def cost(service, size_bytes, port="GE0", *, variant="base", ack_every=None):
    """One demand. Pass an application publication, not a scheduler time slice."""
    if type(size_bytes) is not int or size_bytes <= 0:
        raise ValueError("positive payload bytes")
    if service not in PROFILE or variant not in VARIANTS or port not in ("GE0", "GE1"):
        raise ValueError("unknown service, price or port")
    direction = "rx" if service == "rx" else "tx"
    if ack_every is None:
        ack_every = 19 if direction == "rx" else 11
    if type(ack_every) is not int or ack_every <= 0:
        raise ValueError("positive ACK stride")
    batch, worker, wait = PROFILE[service]
    profile, factor, engine = VARIANTS[variant]
    anchors, prices = _development()
    ref, p = anchors[direction], prices[profile]
    # Per-write segmentation and tail ACK, including short final writes.
    full, tail = divmod(size_bytes, WRITE)
    width = _ceil(WRITE, MSS)
    segments = full*width + _ceil(tail, MSS)
    acks = full*_ceil(width, ack_every) + _ceil(_ceil(tail, MSS), ack_every)
    reference_segments = (32*MIB//WRITE)*width
    irqs = max(1, round(segments*ref["irq"]/reference_segments))
    polls = max(1, round(segments*ref["polls"]/reference_segments))
    # TSO hypothesis: one header and one data descriptor per segment.
    rx, tx = (segments, acks) if direction == "rx" else (acks, 2*segments)
    polls = max(polls, _ceil(rx, 64), _ceil(tx, 64))
    irq_ns = irqs * (p["irq_entry"] + p["mac_irq"] + p["orion"])
    napi_ns = (polls*(p["poll_base"]+p["collect"]) + irqs*p["rearm"]
               + rx*(p["rx_frame"]+p["refill_attempt"]+p["refill_publish"])
               + tx*p["tx_desc"] + _ceil(tx, 16)*p["tx_lock"])
    # TCP outside worker context: ACK handling plus RX groups of at most 16.
    tcp_ns = 1200*(acks + (_ceil(segments, 16) if direction == "rx" else 0))
    ops = engine_bytes = 0
    if service.startswith("smb"):
        n, last = divmod(size_bytes, batch)
        for length, repeats in ((batch, n), (last, int(bool(last)))):
            if repeats:
                calls = sum(lots(length))
                ops += repeats*calls
                if calls:
                    engine_bytes += repeats*(2*length+144+96)
    # 66 B L2/IPv4/TCP + 4 FCS + 8 preamble + 12 IFG. Separate reverse lane.
    return Cost(port, direction, batch, segments, acks, irqs, polls,
                worker*factor*size_bytes/MIB, tcp_ns/1000, irq_ns/1000, napi_ns/1000,
                wait, (size_bytes+90*segments)*.008, acks*90*.008,
                engine_bytes*engine/1000, ops)


def history():
    """Retrospective checks only. No path from these observations into cost()."""
    from qk01.eth06.sustained.review84 import group

    plateau = _read("turn84-v1/plateau-84a")
    smb = _read("live-92-v1/physical")
    if plateau["fit_allowed"] or smb["fit_allowed"]:
        raise ValueError("historical controls required")
    result = {}
    for direction in ("rx", "tx"):
        rows = [r for r in plateau["rows"] if r["role"] == direction and "-dual-" in r["id"]]
        summary = group(rows)
        marks = sorted((r["time"][1]+t, r["port"]) for r in rows for t in r["progress"])
        # Ignore ties. More than one switch contradicts serial whole transfers.
        switches = sum(a != b and t < u for (t,a),(u,b) in zip(marks, marks[1:]))
        result[direction] = dict(MiB_s=summary["body_MiB_s"], switches=switches,
                                 overlap=summary["overlap_fraction"])
    for row in smb["admitted"]:
        result[row["id"]] = dict(cap_B=row["cap_B"], worker_us_MiB=1000*row["worker"]["worker_ms_per_mib"],
                                 gaps_ge_500ms=row["count_ge_500ms"], MiB_s=row["MiB_s"])
    return result
