# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04C. Conditional page and command geometry, not an elapsed-time fit."""

import json
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

SOURCE = (
    Path(__file__).resolve().parents[3]
    / "wiki/docs/testing/evidence/phy01/resume-v1/queues.json"
)
PIN = "8a21a63cf7f52ba12df0fd0ac830afe7e85dd96b0c058f5dbd0d110598d761a9"
PAGE = 4096
BARRIER = (1 << 17) * 512 // PAGE
BIO_VECS = 256
PRD_BYTES = 65536


@dataclass(frozen=True)
class Queue:
    ra_pages: int
    io_pages: int
    segments: int
    segment_pages: int
    dma_boundary_pages: int
    md: bool

    def __post_init__(self):
        if (
            min(
                self.ra_pages,
                self.io_pages,
                self.segments,
                self.segment_pages,
                self.dma_boundary_pages,
            )
            < 1
        ):
            raise ValueError("queue limits")


def phy96():
    data = SOURCE.read_bytes()
    if sha256(data).hexdigest() != PIN:
        raise ValueError("unexpected PHY-01 queue evidence")
    snap = json.loads(data)
    levels = snap["queue"]
    q = levels["md"]
    fields = (
        "logical_block_size",
        "physical_block_size",
        "read_ahead_kb",
        "max_hw_sectors_kb",
        "max_sectors_kb",
        "max_segment_size",
        "max_segments",
        "nomerges",
        "dma_alignment",
    )
    if snap["page_KiB"] * 1024 != PAGE or any(
        item[key] != q[key] for item in levels.values() for key in fields
    ):
        raise ValueError("not a shared set of limits")
    return Queue(
        q["read_ahead_kb"] // 4,
        q["max_sectors_kb"] // 4,
        q["max_segments"],
        q["max_segment_size"] // PAGE,
        PRD_BYTES // PAGE,
        True,
    )


# SYM53c8xx adapter, arm.json queue. Assumed 32-bit boundary, no RAID1 or EDMA.
SYM = Queue(32, 320, 96, 16, (1 << 32) // PAGE, False)


def initial(req, limit):
    """Linux 6.12.119 mm/readahead.c get_init_ra_size()."""
    size = 1 << (req - 1).bit_length()
    if size <= limit // 32:
        return size * 4
    if size <= limit // 4:
        return size * 2
    return limit


def following(size, limit):
    if size < limit // 16:
        return 4 * size
    if size <= limit // 2:
        return 2 * size
    return limit


def windows(
    q,
    read_kib,
    policy="N",
    will_kib=0,
    *,
    file_kib=16384,
    dose_kib=None,
    offset=0,
    lead_kib=0,
    cadence_kib=None,
    warm=False,
):
    """One sequential file description, order-0 pages, successful allocations.

    A read returns exactly the requested data up to EOF. No eviction, writes,
    concurrent invalidation or cancellation of already submitted pages. offset
    is in bytes. W is issued before the read at each cadence, including zero.
    """
    dose = file_kib * 1024 - offset if dose_kib is None else dose_kib * 1024
    cadence = will_kib if cadence_kib is None else cadence_kib
    if (
        policy not in ("N", "S", "R")
        or min(dose, read_kib) <= 0
        or min(offset, lead_kib, will_kib) < 0
        or offset + dose > file_kib * 1024
        or (will_kib and (cadence <= 0 or cadence % read_kib))
    ):
        raise ValueError("invalid read or prefetch schedule")
    eof = (file_kib + 3) // 4
    ra = q.ra_pages * (2 if policy == "S" else 1)
    forced = max(q.io_pages, ra)
    cache = set(range(eof)) if warm else set()
    ahead = set()
    explicit = set()
    produced = []
    calls = Counter()
    start = size = peak = 0
    mark = None

    def issue(kind, first, n, end, marker=None):
        nonlocal mark
        calls[kind] += 1
        # page_cache_ra_unbounded(): a resident page closes the current run.
        run = None
        stop = min(first + n, eof)
        for page in range(first, stop):
            if page in cache:
                if run is not None:
                    produced.append((run, page - run))
                    run = None
                continue
            if run is None:
                run = page
            cache.add(page)
            if marker == page:
                mark = page
            if page >= end:
                ahead.add(page)
            if kind == "will":
                explicit.add(page)
        if run is not None:
            produced.append((run, stop - run))

    def force(kind, first, n, end):
        # force_page_cache_ra caps first, then chunks at 2 MiB.
        count = min(n, forced)
        for i in range(0, count, 512):
            issue(kind, first + i, min(512, count - i), end)

    step = read_kib * 1024
    for pos in range(offset, offset + dose, step):
        calls["read"] += 1
        last = min(pos + step, offset + dose)
        end = (last + PAGE - 1) // PAGE
        if will_kib and not (pos - offset) % (cadence * 1024):
            addr = pos + lead_kib * 1024
            pages = (addr % PAGE + will_kib * 1024 + PAGE - 1) // PAGE
            force("will", addr // PAGE, pages, end)
        for index in range(pos // PAGE, end):
            req = end - index
            limit = max(ra, min(req, q.io_pages))
            if index not in cache:
                if policy == "R":
                    force("forced", index, req, end)
                elif 1 < index == pos // PAGE and pos == offset and req <= limit:
                    # Cold seek, no contiguous history before the first read.
                    issue("standalone", index, req, end)
                else:
                    start, size = index, initial(req, limit)
                    tail = size - req if size > req else size // 2
                    issue("sync", start, size, end, start + size - tail)
            if index == mark:
                mark = None
                start += size
                size = max(size, following(size, limit))
                issue("async", start, size, end, start)
            if index not in cache:
                raise ValueError("uncovered demand")
            if not warm:
                peak = max(peak, len(cache) - (index - offset // PAGE))

    consumed = set(range(offset // PAGE, end))
    pages = sum(n for _, n in produced)
    if pages != (0 if warm else len(cache)):
        raise ValueError("cache conservation")
    return produced, dict(
        calls=dict(calls),
        pages=pages,
        peak_unconsumed_pages=peak,
        ahead_pages=len(ahead),
        ahead_used_pages=len(ahead & consumed),
        explicit_pages=len(explicit),
        explicit_used_pages=len(explicit & consumed),
        abandoned_pages=0 if warm else len(cache - consumed),
        amplification=round(pages * PAGE / dose, 6),
    )


def eprds(address, length):
    """Post-DMA region, independent of disk position. MEM-02 oracle in tests."""
    if address < 0 or length <= 0:
        raise ValueError("invalid DMA mapping")
    return 1 + (address % PRD_BYTES + length - 1) // PRD_BYTES


def _bios(batches, run, pfn0, lba_page, extent, reasons):
    for first, count in batches:
        if first < 0 or count <= 0:
            raise ValueError("invalid page interval")
        disk = lba_page + first + (first // extent if extent else 0)
        vec = []
        for i in range(first, first + count):
            addr = pfn0 + i + (i // run if run else 0)
            adjacent = vec and vec[-1][0] + vec[-1][1] == addr
            if vec and (
                (extent and i % extent == 0) or (not adjacent and len(vec) == BIO_VECS)
            ):
                reasons["extent" if extent and i % extent == 0 else "bio_vec"] += 1
                yield disk, vec
                vec = []
            if not vec and i != first:
                disk = lba_page + i + (i // extent if extent else 0)
            if vec and adjacent:
                vec[-1][1] += 1
            else:
                vec.append([addr, 1])
        yield disk, vec


def _limited(q, vec, reasons):
    # bio_split_rw_at precedes align_to_barrier_unit_end in the stacked path.
    segments = used = 0
    for addr, length in vec:
        while length:
            if used == q.io_pages or segments == q.segments:
                reasons["bytes" if used == q.io_pages else "sg"] += 1
                yield used
                segments = used = 0
            size = min(
                length,
                q.segment_pages,
                q.io_pages - used,
                q.dma_boundary_pages - addr % q.dma_boundary_pages,
            )
            used += size
            segments += 1
            addr += size
            length -= size
    yield used


def _commands(q, disk, vec, reasons):
    for length in _limited(q, vec, reasons):
        while length:
            size = min(length, BARRIER - disk % BARRIER) if q.md else length
            yield size
            disk += size
            length -= size
            if length:
                reasons["barrier"] += 1


def shape(q, batches, *, run=0, pfn0=0, lba_page=0, extent=0):
    """Whole pages of data only. Simulate an extent gap every 'extent' pages.
    A nonzero run spaces memory runs with one unmapped page. DMA is identity.
    Per-member command counts before possible recombination, not wire events.
    """
    if min(run, pfn0, lba_page, extent) < 0:
        raise ValueError("negative layout")
    reasons, sizes = Counter(), Counter()
    bios = sg = peak = prds = pages = 0
    for disk, vec in _bios(batches, run, pfn0, lba_page, extent, reasons):
        bios += 1
        pages += sum(n for _, n in vec)
        # Recount SG independently on the selected member after RAID1 split.
        pos = offset = 0
        for length in _commands(q, disk, vec, reasons):
            sizes[length * 4] += 1
            nr = 0
            while length:
                base, count = vec[pos]
                addr = base + offset
                n = min(
                    count - offset,
                    length,
                    q.segment_pages,
                    q.dma_boundary_pages - addr % q.dma_boundary_pages,
                )
                nr += 1
                if q.md:
                    prds += eprds(addr * PAGE, n * PAGE)
                offset += n
                if offset == count:
                    offset = 0
                    pos += 1
                length -= n
            peak = max(peak, nr)
            sg += nr
    if (
        sum(k * n for k, n in sizes.items()) != pages * 4
        or peak > q.segments
        or max(sizes, default=0) > q.io_pages * 4
    ):
        raise ValueError("report violates queue limits")
    return dict(
        ext4_bios=bios,
        commands=sum(sizes.values()),
        sizes_KiB={str(k): v for k, v in sorted(sizes.items())},
        splits=dict(reasons),
        segments=sg,
        peak_sg=peak,
        eprd=prds if q.md else None,
    )


# Synthetic back-merge audit. Each pair is unique, read-only and unencrypted.
# tuple = (background nice, override); ordinary foreground is always BE4.
PRIORITIES = {
    "A": (0, None),
    "B": (5, None),
    "C": (5, "BE4"),
    "D": (15, None),
    "E": (15, "BE4"),
    "F": (15, "IDLE"),
}


def eligibility(
    q,
    case,
    *,
    size_kib=128,
    gap_pages=0,
    pending=True,
    same_member=True,
    shared_plug=False,
    in_scheduler=True,
    fragmented=False,
    no_merge=False,
):
    """First failed necessary condition; never an assertion of actual merging."""
    nice, override = PRIORITIES[case]
    priority = override or "BE" + str((20 + nice) // 5)
    if size_kib <= 0 or size_kib % 4:
        raise ValueError("whole pages required")
    pages = size_kib // 4
    # Two aligned reads backed by separate contiguous runs or dispersed pages.
    sg = pages if fragmented else (pages + q.segment_pages - 1) // q.segment_pages
    for ok, reason in (
        (gap_pages == 0, "position"),
        (pending, "time"),
        (same_member, "member"),
        (shared_plug or in_scheduler, "visibility"),
        (not no_merge, "policy"),
        (2 * pages <= q.io_pages, "length"),
        (2 * sg <= q.segments, "sg"),
        (priority == "BE4", "priority"),
    ):
        if not ok:
            return reason
    return "eligible"


def batch_window(kib, depth, rate_mib_s, batch=16, bulk=60):
    """Restricted mq-deadline read stream, jiffies at 100 Hz.

    Bulk #1 is already on device. Insert a lower-address reader first in
    FIFO, then up to 60 higher-address requests, all BE. Keep tags full.
    No merges, direction change or retries. FCFS device, deterministic rate.
    """
    if min(kib, depth, rate_mib_s, batch, bulk) <= 0:
        raise ValueError("positive service and depth")
    sent, outstanding, dispatched, ticks = 1, 1, 0, 0
    while True:
        if outstanding >= depth:
            outstanding -= 1
            dispatched += kib
            ticks = dispatched * 100 // (rate_mib_s * 1024)
        if sent > bulk or (sent % batch == 0 and ticks >= 50):
            return dict(
                ahead_KiB=sent * kib,
                check_tick=ticks,
                outstanding_at_dispatch=outstanding,
                dispatch_ms=round(dispatched * 1000 / (rate_mib_s * 1024), 3),
                start_ms=round(sent * kib * 1000 / (rate_mib_s * 1024), 3),
            )
        sent += 1
        outstanding += 1


TRIALS = {
    # read size, policy (R means RANDOM), WILLNEED window, all in KiB
    "A": (128, "N", 0),
    "B": (128, "S", 0),
    "C": (256, "N", 0),
    "D": (512, "N", 0),
    "E": (1024, "N", 0),
    "F": (128, "N", 512),
    "G": (128, "N", 1024),
    "H": (512, "R", 0),
    "I": (1024, "R", 0),
    "J": (128, "R", 512),
    "K": (128, "R", 1024),
    "L": (128, "S", 512),
    "M": (128, "S", 1024),
}


def report():
    q = phy96()
    cases = {}
    for key, args in TRIALS.items():
        spans, reads = windows(q, *args)
        cases[key] = dict(
            read_KiB=args[0],
            advice=args[1],
            will_KiB=args[2],
            **reads,
            compact=shape(q, spans),
            dispersed=shape(q, spans, run=1),
            sym_dispersed=shape(SYM, spans, run=1)["commands"],
        )
    # guest.c consumes a prefix of a longer file, not a read up to EOF.
    guest = {}
    more = {
        "N": (64, "N", 0),
        "O": (128, "N", 256),
        "P": TRIALS["F"],
        "Q": TRIALS["G"],
        "T": TRIALS["F"],
        "V": TRIALS["D"],
    }
    for key, args in (TRIALS | more).items():
        guest[key] = {}
        for dose in (1024, 16384):
            spans, cost = windows(
                SYM,
                *args,
                file_kib=131072,
                dose_kib=dose,
                lead_kib=args[2] if key in ("P", "Q") else 0,
            )
            guest[key][str(dose)] = dict(
                abandoned_KiB=cost["abandoned_pages"] * 4,
                submitted_KiB=cost["pages"] * 4,
                compact=shape(SYM, spans)["commands"],
                dispersed=shape(SYM, spans, run=1)["commands"],
            )
    thresholds = {}
    for kib in (
        64,
        120,
        128,
        180,
        256,
        384,
        508,
        512,
        516,
        540,
        768,
        1020,
        1024,
        1028,
        1276,
        1280,
        1284,
        2048,
        8192,
    ):
        spans, info = windows(q, kib, file_kib=kib)
        thresholds[str(kib)] = {
            "first_span_KiB": spans[0][1] * 4,
            "commands_by_run_pages": {
                str(run): shape(q, spans, run=run)["commands"]
                for run in (0, 1, 2, 4, 16)
            },
            "sg_compact": shape(q, spans)["segments"],
            "sg_shift_4KiB": shape(q, spans, pfn0=1)["segments"],
        }
    # MC-05/06. Same consumer, full dose and early disconnect.
    hints = []
    for size, gap, period in (
        (256, 0, 256),
        (512, 0, 512),
        (1024, 0, 1024),
        (1280, 0, 1280),
        (2048, 0, 2048),
        (512, 128, 512),
        (512, 0, 128),
        (512, 0, 1024),
    ):
        for dose in (128, 16384):
            spans, cost = windows(
                q, 128, "N", size, lead_kib=gap, cadence_kib=period, dose_kib=dose
            )
            hints.append(
                dict(
                    will_KiB=size,
                    lead_KiB=gap,
                    period_KiB=period,
                    dose_KiB=dose,
                    commands=shape(q, spans)["commands"],
                    **cost,
                )
            )
    merge = {}
    for key in PRIORITIES:
        counts = Counter(
            eligibility(
                q, key, size_kib=k, fragmented=f, gap_pages=g, pending=p, same_member=s
            )
            for k in (64, 128, 256, 512, 1024)
            for f in (False, True)
            for g in (0, 1)
            for p in (False, True)
            for s in (False, True)
        )
        merge[key] = dict(counts)
    offset, _ = windows(q, 512, "R", offset=512, dose_kib=512)
    controls = {
        "512KiB_offset512B_dispersed": shape(q, offset, run=1),
        "1MiB_cross_barrier": shape(q, [(0, 256)], lba_page=BARRIER - 128),
        "1MiB_extent_gap_half": shape(q, [(0, 256)], extent=128),
        "1MiB_isolated_pair_runs": shape(q, [(0, 256)], run=2),
        "1MiB_shifted_4KiB": shape(q, [(0, 256)], pfn0=1),
    }
    return {
        "source_sha256": PIN,
        "fit_allowed": False,
        "cold_16MiB": cases,
        "controls": controls,
        "guest_source": "arm.json queue",
        "guest_prefix_KiB": guest,
        "queue_96": vars(q),
        "conditional_guest": vars(SYM),
        "single_read_KiB": thresholds,
        "hint_sweep": hints,
        "pair_exclusions": merge,
        "expiry_15MiB": [
            dict(
                KiB=k,
                tags=d,
                batch=b,
                MiB_s=20,
                **batch_window(k, d, 20, b, 15360 // k - 1),
            )
            for d in (1, 31)
            for k in (256, 512, 1024, 1280)
            for b in (8, 16)
        ],
        "expiry": [
            dict(KiB=k, tags=d, batch=b, MiB_s=r, **batch_window(k, d, r, b))
            for d in (1, 31)
            for k in (128, 256, 512, 1024, 1280)
            for b in (8, 16)
            for r in (32, 128)
        ],
    }
