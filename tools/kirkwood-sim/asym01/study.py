# SPDX-License-Identifier: GPL-3.0-or-later
"""ASYM-01. Integer ns, full MSS. No network or MMIO."""
import json
import sys
from collections import Counter, deque
from heapq import heappop, heappush
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from sim07c.ackclock import simulate
from sim07c.gro import FRAME, MSS, peak as window_peak

DATA = HERE.parents[2] / "wiki/docs/testing/evidence"
TOKEN, THRESHOLD = 288, 1536 * 64
PERIOD = 191971
COAL = ((250 * 200000000 + 31999999) // 64000000) * 320


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


class Gate:
    """900 Mbit/s, continuous TX refill, one active limiter, signed balance."""
    def __init__(self, kib, initial=None, phase=0, token=TOKEN):
        self.token, self.overhead = token, 90
        self.limit = kib * 1024 * 64
        self.credit = self.limit if initial is None else initial
        self.phase = phase
        self.last = 0

    def ticks(self, t):
        return (t + self.phase) // 40

    def admit(self, t, size=MSS):
        check(t >= self.last and self.limit > THRESHOLD, "ineligible")
        c = min(max(self.limit, self.credit),
                self.credit + (self.ticks(t) - self.ticks(self.last)) * self.token)
        if c <= THRESHOLD:
            n = (THRESHOLD - c) // self.token + 1
            t = (self.ticks(t) + n) * 40 - self.phase
            c = min(self.limit, c + n * self.token)
        self.last = t + (size + 90)*8
        self.credit = min(max(c, self.limit), c - (size + self.overhead) * 64
                          + (self.ticks(self.last) - self.ticks(t)) * self.token)
        return t


def train(cap, initial, idle=0, historical=False):
    gate = Gate(cap, initial)
    t = idle
    done = 0
    boundary = 252 * 1024
    for _ in range(4096):
        size = min(MSS, boundary - done) if historical else MSS
        if gate.admit(t, size) > t:
            return done
        t = gate.last
        done += size
        if done == boundary:
            boundary += 256 * 1024
    raise ValueError("unbounded")


def quantiles(ts):
    gaps = sorted(b-a for a, b in zip(ts, ts[1:]))
    return [gaps[(len(gaps)*p-1)//100] for p in (50, 95, 99, 100)]


def run(profile="REF", period=PERIOD, credit=32, coal=COAL, ring=64,
        service=800, count=724, group=0, mib=0, phase=0, pause=0, pair=False, delayed=False, overhead=90):
    """G13 receiver with an additional ACK gate at the NAS and TX scheduling."""
    check(credit > 0 and count > 1 and ring > 0 and bool(group) == bool(mib), "input")
    events = [(0, "return", 0)]
    ready = deque()
    free = ring
    sent = acked = line = back = irq = cleaned = peak = 0
    busy = False
    ack_frames = 0
    last_ack = -coal
    groups, delivered, wire, releases = [], [], [], Counter()
    check(profile in ("PORT16","PORT32","NEAR","REF","PACE","EJP2","LOT","TICK"), "profile")
    gate = Gate(int(profile[4:]), phase=phase) if profile.startswith("PORT") else None
    if profile == "NEAR":
        gate = Gate(2, phase=phase, token=318)
    if gate:
        gate.overhead = overhead
    epoch_end = epoch_used = 0
    batch = peak_train = streak = 0
    paused = False

    def add(t, kind, i):
        heappush(events, (t, kind, i))

    while events:
        t, kind, idx = heappop(events)
        if kind == "return":
            if idx:
                releases[t] += idx - acked
            acked = idx
            while sent < min(count, acked + credit):
                offset = sent * MSS
                start = max(line, t)
                if group:
                    # First batch prefetched. Wait for the batch containing the last byte.
                    batch_no = (offset + MSS - 1) // (group * 1024)
                    start = max(start, batch_no * group * 1024 * 10**10 // (mib * 1048576))
                if pause and not paused and sent == count // 2:
                    start = max(start, line + pause)
                    paused = True
                if gate:
                    start = gate.admit(start)
                elif profile in ("EJP2", "PACE") and sent:
                    stride = 13675 if profile == "EJP2" else (FRAME * 10 + 8)//9
                    start = max(start, wire[-1] + stride)
                elif profile in ("LOT", "TICK"):
                    # Equal nominal wire budget per 64 KiB payload group or 10 ms tick.
                    epoch = 10**7 if profile == "TICK" else (65536 * FRAME * 10)//(MSS * 9)
                    if start >= epoch_end:
                        epoch_end = start + epoch
                        epoch_used = 0
                    if epoch_used + FRAME * 10 > epoch * 9:
                        start = epoch_end
                        epoch_end += epoch
                        epoch_used = 0
                    epoch_used += FRAME * 10
                streak = streak + 1 if start == line else 1
                peak_train = max(peak_train, streak)
                wire.append(start)
                line = start + FRAME
                sent += 1
                add(line, "arrival", sent)
        elif kind == "arrival":
            if not free:
                return dict(first_drop=idx, peak_used=peak)
            free -= 1
            peak = max(peak, ring - free)
            add(t+1000, "dma", idx)
        elif kind == "dma":
            ready.append(idx)
            if not busy:
                busy = True
                add(max(t, irq), "poll", idx)
        elif kind == "poll":
            irq = t + period
            batch = 0
            add(t+service, "service", ready.popleft())
        else:
            check(kind == "service" and idx == len(delivered)+1, "order")
            delivered.append(t)
            batch += 1
            cleaned += 1
            if cleaned >= 16 or not ready:
                free += cleaned
                cleaned = 0
            if (pair and batch % 2 == 0) or not ready:
                ack_frames += 1
                back = max(back, t) + 720
                raw = back + 10000
                if raw > last_ack:
                    last_ack = raw + coal if delayed else max(raw, last_ack + coal)
                add(last_ack, "return", idx)
            if ready:
                add(t+service, "service", ready.popleft())
            else:
                groups.append(batch)
                busy = False
    check(acked == sent == len(delivered) == sum(groups) == sum(releases.values())
          == count and free == ring, "drain")
    check(0 < len(releases) <= ack_frames <= count, "ACK accounting")
    return dict(first_drop=None, peak_used=peak, peak_train_B=peak_train*MSS,
                ack_frames=ack_frames, ack_per_MiB=round(ack_frames*1048576/(count*MSS), 3),
                peak_period=window_peak(wire, PERIOD), peak_batch=max(groups), polls=len(groups), ack_turns=len(releases),
                largest_release=max(releases.values()), ack_drain_ns=last_ack,
                gaps_ns=quantiles(delivered), wire_spacing_ns=quantiles(wire),
                completion_ns=delivered[-1],
                MiB_s=round(count*MSS*10**9/(1048576*delivered[-1]), 4))


def study():
    check(FRAME == 12304 and COAL == 249920, "units")
    prior = json.loads((DATA/"opt02phy/v1/layout.json").read_text())
    for name, initial in (("retain", TOKEN << 14), ("clamp", 16384*64)):
        old = prior["sensitivity"]["cap16384_threshold1536_"+name]
        check(train(16, initial, historical=True) == old["first_pause_after_B"], "first train")
    for p in (0, 96000, PERIOD, 192000, 250000):
        for credit in (8, 32, 96):
            for pair in (True, False):
                old = simulate(period=p, credit=credit, pair=pair)
                new = run(period=p, credit=credit, coal=0, pair=pair)
                check(old["acks"] == new["ack_frames"], "ACK parity")
                for k in ("first_drop","peak_used","completion_ns","largest_release"):
                    check(old[k] == new[k], "G13 "+k)
    idle = [0,40000,96000,145640,145680,PERIOD,COAL,291280,291320,400000]
    curve = {str(cap): {str(start): [train(cap, start*64, t) for t in idle]
                        for start in (-1538,0,1536,73728)} for cap in (16,32)}
    cases = dict(direct=dict(period=0, coal=0, credit=96),
                 peer_only=dict(coal=0), nas_only=dict(period=0),
                 both={}, pair=dict(pair=True), narrow=dict(credit=16),
                 wide=dict(credit=96), slow=dict(service=16000, credit=96),
                 pause=dict(pause=4200000, credit=96), smb=dict(group=8192,mib=131,count=12000),
                 http=dict(group=256,mib=863,count=5800))
    for k in (64,256,512):
        cases["nfs"+str(k)] = dict(group=k,mib=683,count=5800)
    for p in (32000,96000,160000,191967,192471,224000,249920,320000,500000):
        for c in (0,COAL):
            cases[f"peer{p}_nas{c}"] = dict(period=p, coal=c)
    for c in (32000,64000,128000,192000,250240,500000):
        cases["nas"+str(c)] = dict(coal=c)
    cases.update(delayed=dict(delayed=True), mac_only=dict(overhead=66),
                 wide_mac=dict(overhead=66,credit=96), direct8=dict(period=0,coal=0,count=5800),
                 double8=dict(count=5800), warm64=dict(group=64,mib=900,count=5800),
                 warm256=dict(group=256,mib=900,count=5800),
                 warm512=dict(group=512,mib=900,count=5800))
    profiles = ("REF","PORT16","PORT32","NEAR","PACE","EJP2","LOT","TICK")
    rows = {name:dict(inputs=args, results={s:run(s,**args) for s in profiles})
            for name,args in cases.items()}
    for name,args in reversed(list(cases.items())):
        for s in reversed(profiles):
            check(run(s,**args) == rows[name]["results"][s], "state leak")
    # At full credit ACK batching on the NAS need not change frame count.
    a,b = run(credit=724),run(credit=724, coal=0)
    check(a["ack_turns"] < b["ack_turns"] and a["ack_frames"]==b["ack_frames"]
          and a["completion_ns"]==b["completion_ns"], "notification != DMA")
    check(run(ring=2)["first_drop"] is not None, "overflow")
    return dict(unconstrained_ack_control=[a,b],idle_ns=idle, train_B=curve, cases=rows, g13_controls=30,
                phase_train_B=[train(16,16384*64,t) for t in range(40)],
                defaults=dict(period=PERIOD, credit=32, coal=COAL, ring=64,
                              service=800, count=724, group=0, mib=0, phase=0,
                              pause=0, pair=False, delayed=False, overhead=90))


if __name__ == "__main__":
    print(json.dumps(study(), indent=2, sort_keys=True))
