# SPDX-License-Identifier: GPL-3.0-or-later
"""Private acquisition only. Reuse the two isolated QK guests and endpoint checks."""

import asyncio
import json
import struct
import sys
import time
from pathlib import Path
from unittest.mock import patch

import inputs
from eth06.qk_tcp import run
from eth06.sequence import _distance, _options

DISK = {
    "disk.ext4": "038e1c6b4910639fdb27859031daf80777713a8c1abb0d14009815d6d9bd55e3",
    "seed.dtb": "e8369ee1b012808a719f5008cac12260ed1f3fd4974bd7f87975ac6813a7a6f0",
    "init": "aa85aa1a4a3c905da052a0f537e21fd903d1e6f9e6197cbe41002eeef0483cda",
}


def challenge():
    for src in (0, 1):
        template = plan()[9 * src]
        yield template
        for depth in (4, 8, 16, 24):
            for shift in (-1, 1):
                yield dict(template, scenario="shared", depth=depth, shift_ns=shift)
        for overtake in (2, 8):
            yield dict(template, scenario="short", overtake=overtake)
        yield dict(template, scenario="end")


def plan():
    return [
        {
            "source": i,
            "size": 65536,
            "writes": 1,
            "count": 12,
            "rate": 4,
            "wire_mbps": 100,
            "pause_ms": 100,
            "mode": "hold" if scenario == "hold" else "native",
            "scenario": scenario,
        }
        for i in [0, 1]
        for scenario in [
            "start",
            "drop",
            "short",
            "late",
            "hold",
            "split",
            "shifted",
            "shared",
            "end",
        ]
    ]


class Bridge(run.Conditioner):
    def __init__(self, case):
        super().__init__(case)
        self.rows = []
        self.origin = None
        self.ts0 = {}
        self.out = 0
        self.cross = []
        self.reached = False
        self.cross_drop = 0
        self.cross_served = 0
        self.prev_burst_end = 0
        self.saved = None

    def serve(self, arrival, cost):
        if self.out - arrival + cost > self.case.get("depth", 8) * 1538 * 80:
            return None
        self.out = max(arrival, self.out) + cost
        return self.out

    def schedule(self, now, side, frame, queue):
        due = super().when(now, side, frame)
        if frame[12:14] != b"\x08\x00" or frame[23] != 6 or self.base is None:
            return due, None
        offset = 14 + (frame[14] & 15) * 4
        seq, ack, h, f = struct.unpack_from("!IIBB", frame, offset + 4)
        head = offset + (h >> 4) * 4
        n = 14 + int.from_bytes(frame[16:18], "big") - head
        options = frame[offset + 20 : head]
        data = side == self.case["source"]
        if (data and not n) or (not data and not f & 16):
            return due, None
        self.origin = self.origin or now
        start = _distance(seq if data else ack, self.base)
        sacks = [
            [_distance(a, self.base), _distance(b, self.base)]
            for a, b in _options(options, f)[1]
        ]
        ts = None
        if options.startswith(b"\x01\x01\x08\x0a"):
            stamp = struct.unpack_from("!I", options, 4)[0]
            ts = _distance(stamp, self.ts0.setdefault(side, stamp))
        row = {
            "in_ns": now - self.origin,
            "wire_ns": due - self.origin,
            "out_ns": None,
            "edge": start,
            "B": n,
            "ts": ts,
            "sack": sacks,
        }
        self.rows.append(row)
        if not data:
            return due, row
        scenario = self.case["scenario"]
        target = 3 * self.period + 4 * 1448
        hit = not self.reached and start <= target < start + n
        if start < 3 * self.period:
            self.prev_burst_end = self.out
        if hit:
            self.reached = True
            if scenario in ("shared", "shifted", "split"):
                begin = (
                    due
                    + self.case.get("shift_ns", 0)
                    - (5000000 if scenario == "shifted" else 0)
                )
                self.cross = [begin + i * 1538 * 80 for i in range(16)]
                if scenario == "shifted":
                    prior = self.out
                    if (
                        self.prev_burst_end > begin
                        or self.cross[-1] + 1538 * 80 > self.first_wire
                    ):
                        raise ValueError("overlapping shifted control")
                    self.out = self.prev_burst_end
                    for t in self.cross:
                        if self.serve(t, 1538 * 80) is None:
                            raise ValueError("shifted drop")
                        self.cross_served += 1
                    self.out = prior
                    self.cross.clear()
                if scenario == "split":
                    self.cross_served = len(self.cross)
                    self.cross.clear()
        if start >= 3 * self.period and not hasattr(self, "first_wire"):
            self.first_wire = due
        while self.cross and self.cross[0] <= due:
            if self.serve(self.cross.pop(0), 1538 * 80) is None:
                self.cross_drop += 1
            else:
                self.cross_served += 1
        finish = self.serve(due, (max(60, len(frame)) + 24) * 80)
        if finish is None or (hit and scenario == "drop"):
            self.drop += 1
            return None
        row["service_ns"] = finish - self.origin
        if hit and scenario in ("short", "late"):
            self.pending += 1
            packet = (frame, finish, self, row)
            if scenario == "late":
                when = finish + 30000000
                asyncio.get_running_loop().call_later(
                    max(0, (when - time.monotonic_ns()) / 1e9),
                    queue.put_nowait,
                    (frame, when, self, row),
                )
            else:
                self.saved = packet
                self.remaining = self.case.get("overtake", 1)
            return None
        return finish, row

    def metrics(self):
        if not self.reached or self.saved or self.cross:
            raise ValueError("incomplete intervention")
        return dict(
            **super().metrics(),
            cross_served=self.cross_served,
            cross_drop=self.cross_drop,
            rows=self.rows,
        )


async def relay(pair, side, state, queue):
    loop = asyncio.get_running_loop()
    while True:
        frame = await loop.sock_recv(pair[side], 65536)
        if not 14 <= len(frame) < 65536:
            raise ValueError("frame")
        now = time.monotonic_ns()
        state["frames"].append((now, side, frame))
        link = state.get("link")
        packet = link.schedule(now, side, frame, queue) if link else (now, None)
        if packet:
            due, row = packet
            if link:
                link.pending += 1
            await queue.put((frame, due, link, row))
            if link and link.saved and row and row["B"]:
                link.remaining -= 1
                if link.remaining:
                    continue
                await queue.put(link.saved)
                link.saved = None


async def forward(sock, queue):
    loop = asyncio.get_running_loop()
    while True:
        frame, due, link, row = await queue.get()
        wait = due - time.monotonic_ns()
        if wait > 0:
            await asyncio.sleep(wait / 1e9)
        await loop.sock_sendall(sock, frame)
        now = time.monotonic_ns()
        if link:
            link.pending -= 1
            link.max_error = max(link.max_error, now - due)
            if row:
                row["out_ns"] = now - link.origin


def acquire(lab, extended=False):
    disk = lab / "lab-results/eth-06/a/qk2"
    pins = json.loads((inputs.HERE / "inputs.json").read_bytes())["sha256"]
    for key in ("qemu", "system_arm", "kernel", "kconfig", "dtb"):
        if inputs.sha(lab / inputs.LAB[key]) != pins[key]:
            raise ValueError(key)
    for name, pin in DISK.items():
        if inputs.sha(disk / name) != pin:
            raise ValueError(name)
    with patch.multiple(run, Conditioner=Bridge, relay=relay, forward=forward):
        asyncio.run(run.run(lab, disk, list(challenge()) if extended else plan()))


if __name__ == "__main__":
    acquire(Path(sys.argv[1]).resolve(), sys.argv[2:] == ["--challenge"])
