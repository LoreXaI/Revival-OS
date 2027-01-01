# SPDX-License-Identifier: GPL-3.0-or-later
"""Order-zero eligible marker geometry. Hypotheses, no device dispatch."""
from raid1read03.policy import BASE, FULL, MIB

MODES = ("REF", "GROW512", "NATIVE512", "BOUNDED")
TRAIN = 130


def low(*, free, reserve, inactive, total, dirty=0, writeback=0):
    return free < reserve + 256 and inactive < total//32 + dirty + writeback


def route(mode, pages, *, first=32, pressure=(0, 0), train=TRAIN):
    """Cold contiguous read with EOF well beyond the cut. Pressure in pages."""
    if mode not in MODES or pages <= first or first < 0:
        raise ValueError("invalid arm or range")
    idx = first
    frontier = first+BASE
    sequence = large = markers = mid = 0
    size = BASE
    promoted = resumed = contraction = None
    while idx < pages:
        lead = frontier - idx
        if mode == "REF":
            size = BASE
        elif mode == "GROW512":
            size = FULL if idx-first >= 4096 else BASE
        elif pressure[0] <= idx < pressure[1]:
            if size > BASE and contraction is None:
                contraction = dict(at_page=idx, retained_pages=lead)
            size = BASE
            sequence = 0
        elif sequence < train:
            size = BASE
            sequence += 1
        else:
            size = min(FULL, 2*size)
        if size > BASE:
            if promoted is None:
                promoted = idx
            if contraction is not None and resumed is None:
                resumed = idx
        if size == FULL:
            large += min(size, max(0, pages-frontier))
        if size == 64:
            mid += 1
        # Linux marks start + size - async_size. Previously issued data
        # remains resident here even on a contraction. No retroactive trim.
        async_pages = size if mode == "NATIVE512" else BASE
        frontier += size
        idx = frontier-async_pages
        markers += 1
    return dict(first_page=promoted, issued512_used_pages=large,
                step64_count=mid, markers=markers, extra_kib=4*(frontier-pages),
                contraction=contraction, resumed_page=resumed)


def summary(mode):
    rows = {str(cut): route(mode, cut//4)
            for cut in (16384, 16576, 16768, 16832, 16960, 17408, 264*1024, 512*1024)}
    # Descriptive, uniform over the chosen cuts, never a service distribution.
    sweep = {}
    for name, a, b in (("transition", 16, 20), ("steady", 48, 49)):
        tails = [route(mode, cut)["extra_kib"] for cut in range(a*MIB, b*MIB, 16)]
        sweep[name] = dict(count=len(tails), min_kib=min(tails), max_kib=max(tails),
                           mean_kib=sum(tails)/len(tails))
    # Headroom if already queued pages are all ready, at fixed consumption.
    lead = FULL if mode == "NATIVE512" else BASE
    return dict(cuts_kib=rows, sweep=sweep,
                lead_us_by_mib_s={str(rate): round(1e6*lead/MIB/rate) for rate in (80, 100, 120)},
                pressure_48_64=route(mode, 264*MIB, pressure=(48*MIB, 64*MIB)),
                displaced_grid=route(mode, 264*MIB, first=48),
                phase_sensitivity=[
                    dict(marker=first, renewals=n, extra_kib={
                        str(cut): route(mode, cut//4, first=first, train=n)["extra_kib"]
                        for cut in (16576, 16960, 17408)})
                    for first in (32, 48) for n in (129, 130)])


def evaluate():
    return {m: summary(m) for m in MODES}
