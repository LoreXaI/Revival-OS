# SPDX-License-Identifier: GPL-3.0-or-later
"""Eligible ext4 markers, pages of 4 KiB. No block or transport simulator."""
from dataclasses import dataclass

from raid1read02.layout.layout import Layout
from sim09.readahead import Growth, MIB, pause_misses

BASE = 32
COLD = 4160
WARM = 512
FULL = 128
STATIC = {"REF": 32, "MD256": 64, "MD512": 128, "MD1024": 256}
GROW = {"GROW512": 128, "GROW1024": 256}
VARIANTS = (*STATIC, *GROW, "ADAPTIVE-open", "ADAPTIVE")


@dataclass
class Adaptive:
    last_idx: int = 0
    begin: int = 0
    target: int = 0
    earned: bool = False
    warm: bool = False

    def issue(self, idx, eof, *, valid=True, guarded=False, cap=FULL, elapsed_ticks=0):
        if guarded or cap == BASE:
            self.earned = self.warm = False
            self.target = 0
            return BASE
        if elapsed_ticks > 200 or abs(idx-(self.target or self.last_idx)) > 96:
            self.earned = self.warm = False
            self.target = 0
        self.last_idx = idx
        if not valid:
            self.target = 0
            return BASE
        if not self.target or idx != self.target:
            self.warm = self.earned
            self.begin = idx
        threshold = WARM if self.warm else COLD
        distance = idx - self.begin
        step = BASE
        if distance >= threshold:
            larger = min(cap, 64 if distance < threshold + WARM else FULL)
            if eof-idx >= BASE + larger:
                step = larger
                self.earned = True
        self.target = idx + step
        return step


@dataclass(frozen=True)
class Case:
    pages: int = 264*MIB
    req: int = 16
    extent: int = 0
    eof: int = 4*1024*MIB
    # Guard intervals are imposed, not inferred from service names.
    guard: tuple = (0, 0)
    cap: int = FULL
    # Shift a single valid marker, then continue on the new grid.
    slip: int = 0
    stall_ticks: int = 0


CASES = {
    "small-file": Case(pages=2*MIB, eof=2*MIB),
    "stop16": Case(pages=16*MIB),
    "stop16+192KiB": Case(pages=16*MIB+48),
    "stop16+384KiB": Case(pages=16*MIB+96),
    "sparse-ranges": Case(pages=8*MIB, extent=64),
    "stream-seek8MiB": Case(pages=64*MIB, extent=8*MIB),
    "local": Case(req=32),
    "larger-than-RAM": Case(pages=1024*MIB),
    "eof": Case(eof=264*MIB),
    "NFS-N256-req32": Case(req=32),
    "NFS-N256-req64": Case(req=64),
    "HTTP-ReadyMedia-req16": Case(req=16),
    "SMB-CTR-req256": Case(req=256),
    "slip+32": Case(slip=32),
    "slip+128": Case(slip=128),
    "stall-201-ticks": Case(stall_ticks=201),
    "two-readers-or-writer": Case(guard=(48*MIB, 96*MIB)),
    "pressure": Case(guard=(96*MIB, 144*MIB)),
    "RAID-maintenance-or-external-veto": Case(guard=(0, 264*MIB)),
    "SMART-without-pressure": Case(),
    "cap128": Case(cap=32),
    "cap256": Case(cap=64),
}


def replay(name, case):
    """Cold windows, no reuse across ranges. Full windows on static arms.

    req is the *internal* req_count at a marker, not the RPC size. If larger
    than 32, no selective grants. Native demand expansion is outside this model.
    """
    if name not in VARIANTS:
        raise ValueError("variant")
    if case.req > BASE:
        # Validity alone decides eligibility here. Native I/O could exceed
        # the nominal window. Leaving it unmeasured avoids a fictitious tail.
        return {"grants": 0, "native_geometry": None}
    hist = Growth(GROW[name]) if name in GROW else None
    newer = Adaptive() if name.startswith("ADAPTIVE") else None
    extent = case.extent or case.pages
    base = STATIC.get(name, BASE)
    first = after = None
    renewals = grants = extra = full = mid = down = 0
    slipped = False
    for done in range(0, case.pages, extent):
        start = 2*done
        end = start + min(extent, case.pages-done)
        if end > case.eof:
            raise ValueError("range past EOF")
        idx = start + base
        previous = base
        while idx < end:
            elapsed = 0
            if (case.slip or case.stall_ticks) and not slipped and idx >= 117*MIB:
                elapsed = case.stall_ticks
                idx += case.slip
                slipped = True
                if idx >= end:
                    raise ValueError("slip past end")
            valid = case.eof >= 32*MIB
            step = base
            if hist and hist.grant(idx, case.eof, req=case.req):
                step = hist.step
            if newer:
                active = name == "ADAPTIVE" and case.guard[0] <= idx < case.guard[1]
                step = newer.issue(idx, case.eof, valid=valid, guarded=active, cap=case.cap,
                                   elapsed_ticks=elapsed)
            if step > base:
                first = idx if first is None else first
                if after is None and (slipped or (case.guard[1] and idx >= case.guard[1])):
                    after = idx
                grants += 1
            renewals += 1
            # Only the useful part of the issued range, never the trailing lead.
            used = max(0, min(step, end-idx-base))
            if step == FULL:
                full += used
            if step == 64:
                mid += used
            down += int(step < previous)
            previous = step
            idx += step
        extra += min(case.eof, idx+base)-end
    return dict(first_page=first, grants=grants, markers=renewals,
                extra_kib=extra*4, downshifts=down, first_after_event_page=after,
                useful512_pages=full, useful256_pages=mid)


def alternatives():
    levels = (("single", 1), ("linear", 2), ("raid1", 2), ("raid1", 3),
              ("raid1", 4), ("raid0", 2), ("raid5", 3), ("raid6", 4), ("raid10", 4))
    return dict(conditional_ra_kib={f"{kind}-{n}": Layout(kind, n).limits()["ra_commit"]
                                    for kind, n in levels},
                pause_pressure_sync_pages_2MiB={str(future): pause_misses(2*MIB, future)
                                                for future in (0, 64, 160)})


def stop_sweep():
    """Equal weights for 64 KiB boundaries, not a population distribution."""
    points = {"transition": range(16*MIB, 20*MIB, 16),
              "steady": range(48*MIB, 49*MIB, 16)}
    result = {}
    for period, stops in points.items():
        tails = {arm: [replay(arm, Case(pages=n))["extra_kib"] for n in stops]
                 for arm in ("REF", "GROW512", "GROW1024", "ADAPTIVE")}
        result[period] = {
            arm: dict(min_kib=min(samples), max_kib=max(samples),
                      mean_kib=sum(samples)/len(samples), count=len(samples),
                      worse_than_grow512=sum(a > b for a, b in zip(samples, tails["GROW512"])))
            for arm, samples in tails.items()}
    return result
