# SPDX-License-Identifier: GPL-3.0-or-later
"""SIM-09. Marker replay, 4 KiB pages, one pinned ext4 inode.
See diagv3/ra/ra.patch and diagv3/grow512/grow512.patch. Not a BIO model.
"""
from dataclasses import dataclass

MIB = 256  # pages


@dataclass
class Growth:
    step: int
    owner: int = -1
    begin: int = 0
    next_page: int = 0
    conflict: bool = False

    def grant(self, idx, eof, *, reader=0, bdi=32, expected=True,
              req=16, size=32, nominal=32, tail=32, gap=0, random=False):
        self.conflict |= bdi != 32
        if self.conflict or self.owner not in (-1, reader):
            return False
        if (not expected or req > 32 or (size, nominal, tail) != (32, 32, 32)
                or random or eof < 32*MIB or not 0 <= gap <= 32):
            self.next_page = 0
            return False
        self.owner = reader
        if not self.next_page or idx != self.next_page:
            self.begin = idx
        ok = idx-self.begin >= 4096 and eof-idx >= 32+self.step
        self.next_page = idx + (self.step if ok else 32)
        return ok


def stream(step, stop, eof, *, seek=0, other=False):
    """Cold 64 KiB reads. First eligible 32+32 marker at page 32.
    Seek = useful pages per extent, jumping across one equal-sized hole.
    tail_kib covers the final extent, extra_kib includes abandoned extents.
    """
    if not 0 < stop <= eof or step not in (32, 128, 256):
        raise ValueError("geometry")
    policy = Growth(step)
    grants = first = extra = renewals = 0
    extent = seek or stop
    for done in range(0, stop, extent):
        start = 2*done
        end = start + min(extent, stop-done)
        if end > eof:
            raise ValueError("past EOF")
        if start:
            policy.grant(start, eof, expected=False)
        idx = start + 32
        front = min(eof, idx+32)
        while idx < end:
            if other and policy.owner == 0:
                policy.grant(idx, eof, reader=1, expected=False)
            grow = step != 32 and policy.grant(idx, eof)
            if grow:
                first = first or idx
                grants += 1
            renewals += 1
            idx += step if grow else 32
            front = min(eof, idx+32)
        extra += front-end
    return dict(first_page=first or None, grants=grants, markers=renewals,
                extra_kib=extra*4, tail_kib=(front-end)*4)


def renew(cap, req, *, nominal=256, io_pages=320, old=256):
    """BDI 1024, expected async marker, order zero. Zero denotes PAUSE."""
    if cap == 0:
        return 0
    maximum = min(nominal, cap)
    if req > maximum and io_pages > maximum:
        maximum = min(req, io_pages)
    nxt = old*4 if old < maximum//16 else old*2 if old <= maximum//2 else maximum
    size = max(old, nxt)
    return min(size, maximum) if req <= maximum else size


def pause_misses(demand, future):
    """Cold gap after draining previously issued contiguous future pages."""
    return max(0, demand - future)


def evaluate(data):
    profile = data['profile']
    if profile['md_kib'] != 128 or profile['fit_allowed']:
        raise ValueError('H3 profile drift')
    stops = [data['storage'][f'stop16x64/{i}'] for i in range(8)]
    if any(row['main_mib'] != 16 for row in stops):
        raise ValueError('stop dose')
    # Distinct repeated cold arms. No carry-over or wall-clock inference.
    cuts = (4096, 4128, 4144, 36*MIB, 264*MIB)
    arms = {}
    for step in (32, 128, 256):
        rows = [stream(step, cut, 1024*MIB) for cut in cuts]
        arms[str(step*4)] = dict(
            first_page=rows[-1]['first_page'],
            grants=[r['grants'] for r in rows],
            tail_kib=[r['tail_kib'] for r in rows],
            markers_264=rows[-1]['markers'],
            jump=stream(step, 32*MIB, 64*MIB, seek=8*MIB),
            # Non-preemptive service of ONE burst at fixed 80/120 MiB/s,
            # no seek, no splitting, no conversion of markers into IRQs.
            burst_us=[round(step*1e6/(rate*MIB)) for rate in (80, 120)],
            # A second reader becomes ready 2 ms into a contiguous burst.
            second_wait_us=[max(0, round(step*1e6/(rate*MIB))-2000)
                            for rate in (80, 120)])
    return dict(
        native_stop_only=[[r['dose'], r['md_kib'], r['metrics']['extra_kib']]
                          for r in stops],
        bdi128=dict(cold64_stop_kib=[4*p for p in cuts], arms_kib=arms,
                    jump_mib=8, burst_mib_s=[80, 120], second_arrival_us=2000,
                    second_model='FIFO single disk, one unsplit burst, seek excluded',
                    scope='ideal markers, no eviction, req >32 pages breaks streak'),
        bdi1024=dict(
            cap_kib=[128, 256, 'pause'], io_pages_assumed=320,
            old_pages_retained_at_marker=256,
            pause_future_pages=[0, 256, 480],
            pause_sync_calls_by_mib={str(n): [pause_misses(n*MIB, future)
                                              for future in (0, 256, 480)]
                                     for n in (2, 8)},
            next_pages_by_req_kib={str(req*4): [renew(c, req) for c in (32, 64, 0)]
                                   for req in (16, 64, 256)},
            pause_sync_pages_per_miss=1))
