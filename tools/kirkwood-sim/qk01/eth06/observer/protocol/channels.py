"""Offline qualification of the historical two independent monitor threads.

No SSH, no sockets. The peer generates synthetic observations via pipes. The
clock and monitor are unchanged. Timings are checks on protocol semantics,
never CPU or network observations. Run using Python with assertions enabled.
"""
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path
import runpy
import sys
import threading
import time

PINS = ("9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996",
        "8d8d622eb4817c6225cfb1554335d76804c3d0a7d3f78743ae3e9b45262309ed")
KEY = "a"*64


def load(paths):
    if not __debug__ or len(paths) != len(PINS):
        raise ValueError("two pinned sources required, no -O")
    for path, digest in zip(paths, PINS):
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError("wrong monitor or decoder")
    guard, quiet = (runpy.run_path(str(p)) for p in paths)
    assert guard["TIMINGS"] == {"irq": (1, 3, 8), "health": (4, 9, 10)}
    assert guard["IRQ_LIMIT"] == 5500
    return guard, quiet


def bind_pair(guard, quiet, anchors):
    bind = quiet["bind"]
    decode = quiet["decoder"](guard["decode"], anchors)
    monitor = bind(guard["monitor"], decode=decode)
    return contextmanager(bind(guard["watching"].__wrapped__, monitor=monitor))


def peer(role, fault):
    for seq, request in enumerate(sys.stdin, 1):
        assert request == f"{seq}\n"
        prefix = ("a=407,1000 " if role == "health" else "a=408,1001 ") if seq == 1 else ""
        if seq == 2:
            if fault == "eof":
                return
            if fault == "silent":
                # Wait until the monitor closes stdin.
                assert sys.stdin.read() == ""
                return
            if fault == "lag":
                time.sleep(2.4)
            if fault == "sequence":
                seq += 1
        up = 200 + seq * (4 if role == "health" else 1)
        fields = " passed,good,3 passed,good,4" if role == "health" else ""
        irq = "-" if role == "health" else str(100 + seq)
        print(f"{prefix}{seq} {KEY}{fields} obs={up}.00,{irq},0,0,0", flush=True)


def check_timing(rows, period):
    ok = [r for r in rows if "failure" not in r]
    for i, row in enumerate(ok):
        assert row["sample"] == i + 1 and row["host_reply_s"] >= row["host_send_s"]
        if i:
            prev = ok[i-1]
            assert row["host_send_s"] >= max(prev["host_reply_s"], prev["host_send_s"]+period)
    return ok


def run_case(guard, quiet, case):
    target, mode = case
    records, anchors = {}, {}
    watching = bind_pair(guard, quiet, anchors)
    stop = threading.Event()
    def observe(role):
        cmd = [sys.executable, "-B", __file__, "peer", role, mode if role == target else "ok"]
        baseline = guard["Sample"].parse("200.00,100,0,0,0", "irq")
        def save(events, rc):
            assert role not in records
            records[role] = (events, rc)
        return watching(cmd, role, KEY, baseline, stop, save, lambda p: p.kill())
    # The channel under stress starts second, while its peer is already ready.
    other = "irq" if target == "health" else "health"
    try:
        with observe(other), observe(target):
            if mode == "lag":
                assert not stop.wait(7.5)
            else:
                assert stop.wait(15)
    except RuntimeError:
        assert stop.is_set() and mode != "lag"
    assert set(records) == {"health", "irq"} and len(anchors) == 2
    for role, (rows, rc) in records.items():
        check_timing(rows, guard["TIMINGS"][role][0])
        assert rc == 0
    rows = records[target][0]
    other_rows = records[other][0]
    assert all("failure" not in row for row in other_rows)
    if mode == "lag":
        assert not stop.is_set() and all("failure" not in row for row in rows)
        t0, t1 = rows[1]["host_send_s"], rows[1]["host_reply_s"]
        assert sum(t0 < r["host_send_s"] <= r["host_reply_s"] < t1 for r in other_rows) >= 2
        return "irq_continued"
    expected = {"silent": "heartbeat-expired", "eof": "ssh-eof",
                "sequence": "malformed-heartbeat"}[mode]
    assert stop.is_set() and rows[-1]["failure"] == expected, rows
    if mode == "silent":
        delay = rows[-1]["client_s"] - rows[-2]["host_reply_s"]
        limit = guard["TIMINGS"][target][1]
        assert limit <= delay < limit + 1
        if target == "health":
            assert len(other_rows) >= 9
    return expected


def main(args):
    if args[0] == "peer":
        peer(*args[1:])
        return
    guard, quiet = load(args)
    cases = [(role, m) for role in ("health","irq") for m in ("eof","silent","sequence")]
    cases.append(("health", "lag"))
    with ThreadPoolExecutor(max_workers=7) as pool:
        results = list(pool.map(lambda c: run_case(guard,quiet,c), cases))
    print(json.dumps(dict(schema="eth06-two-pipes-v1", sources=PINS,
                          physical=False, fit_allowed=False, timing_s=guard["TIMINGS"],
                          outcomes={"_".join(k):v for k,v in zip(cases,results)}),
                     indent=2,sort_keys=True))


if __name__ == "__main__":
    main(sys.argv[1:])
