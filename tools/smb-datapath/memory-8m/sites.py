"""Decode the pinned ARM observer's single-response records. No addresses."""
from collections import Counter
import re

SITES = ("aad_alloc", "aad_copy", "message_alloc", "head", "body", "data", "grow", "contiguous",
         "head_out", "body_out", "data_out", "tag_out", "aad_free", "message_free")
SAMPLES = ("allocated", "after_header", "after_body", "after_payload", "grown", "source")
FLAGS = ("source_repeats", "initial_repeats", "initial_equals_previous_grown",
         "grown_repeats", "moved")
PAGE = 4096


def check(ok, label):
    if not ok:
        raise ValueError(label)


def pages(offset, size):
    return (offset + size + PAGE-1)//PAGE


def parse_site(raw, n):
    check(type(raw) is bytes and 0 < len(raw) <= 131072 and raw.endswith(b"\n"), "invalid input")
    lines = raw.split(b"\n")[:-1]
    check(type(n) is int and 0 < n <= 256 and len(lines) == n, "incomplete coverage")
    result = []
    for i, line in enumerate(lines, 1):
        check(re.fullmatch(rb"(?:-?[0-9]{1,20},){39}-?[0-9]{1,20}", line), "malformed record")
        fields = list(map(int, line.split(b",")))
        start, finish, cpu, length, count, rc, serial, bad, seen = fields[:9]
        check(0 < start <= finish < 2**64 and 0 <= cpu < 2**64 and length in (122960, 65616)
              and count == 3 and not rc and serial == i and not bad and seen == len(SITES)
              and (not result or result[-1]["end_ns"] <= start), "invalid observation or site coverage")
        source, initial, grown = fields[9:12]
        check(all(0 <= v < PAGE for v in (source, initial, grown)), "bad offset")
        check(all(v in (0, 1) for v in fields[12:17]), "bad recurrence flags")
        repeat = dict(zip(FLAGS, map(bool, fields[12:17])))
        check(repeat["moved"] or initial == grown, "inconsistent growth")
        if not result:
            check(not any(fields[12:16]), "missing first record")
        else:
            prev = result[-1]
            for yes, off, old in zip(fields[12:16], [source, initial, initial, grown],
                                     ["source", "initial", "grown", "grown"]):
                check(not yes or off == prev["offsets"][old], "inconsistent address recurrence")
        page_counts = dict(initial=pages(initial, length), grown=pages(grown, length+16),
                           source=pages(source, length-80))
        limits = [page_counts["initial"]]*4 + [page_counts["grown"], page_counts["source"]]
        check(all(-1 <= v <= limit for v, limit in zip(fields[17:23], limits)), "invalid residency")
        resident = {k: v if v >= 0 else None for k, v in zip(SAMPLES, fields[17:23])}
        empty, minor, major = fields[23:26]
        sites = dict(zip(SITES, fields[26:]))
        check(all(0 <= v < 2**31 for v in fields[23:]) and minor >= sum(sites.values()), "bad interval")
        result.append(dict(sequence=i, start_ns=start, end_ns=finish, thread_cpu_ns=cpu,
                           message_bytes=length, site_count=seen, offsets=dict(source=source, initial=initial,
                           grown=grown, data_in_initial=(initial+80)%PAGE), recurrence=repeat,
                           resident_pages=resident, page_counts=page_counts,
                           missing_reason={k:"mincore_unavailable" for k,v in resident.items() if v is None},
                           minor_by_site=sites, empty_minflt=empty, thread_minflt=minor, thread_majflt=major,
                           unattributed_minflt=minor-sum(sites.values())))
    return result


def summarize(rows):
    counts = Counter(r["message_bytes"] for r in rows)
    sites = {k: sum(r["minor_by_site"][k] for r in rows) for k in SITES}
    return dict(records=len(rows), message_histogram=dict(counts), faults_by_site=sites,
                thread_minflt=sum(r["thread_minflt"] for r in rows),
                thread_majflt=sum(r["thread_majflt"] for r in rows),
                empty_minflt=sum(r["empty_minflt"] for r in rows),
                unattributed_minflt=sum(r["unattributed_minflt"] for r in rows),
                recurrence={k: sum(r["recurrence"][k] for r in rows) for k in FLAGS},
                realloc_calls=3*len(rows), free_calls=2*len(rows),
                requested_bytes=sum((2*k+48)*n for k,n in counts.items()),
                logical_peak_bytes=max(counts)+48, message_copy_bytes=2*sum(k*n for k,n in counts.items()))
