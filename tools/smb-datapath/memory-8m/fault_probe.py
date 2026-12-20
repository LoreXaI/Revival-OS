"""B1 process and thread fault attribution around the unmodified GnuTLS TX call."""
import argparse
from collections import Counter
import fcntl
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import signal
import subprocess
import tempfile

import fault_runner as b1

HERE = Path(__file__).resolve().parent
SRC = HERE / "aead-faults.c"
PINS = {
    "aead-diag.py": "a2bcca974c750daabe188da796ad0f22f4a50b080a951c15858b8c09ebb0042c",
    "aead-diag-reduce.py": "8b8e7dfa8e719b8c4033ee050633e1055953730e5857a422111fa12ce4cf2791",
    "aead-diag-launch.arm": "3508f5b28c9279402128d73642252325224bafe340a4830d549712615ae8946b",
}
FLAGS = ["-O2", "-Wall", "-Wextra", "-Werror", "-fPIC", "-shared"]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def faults(rows, offset):
    """Intervals only. Thread ids can change between calls so never subtract across calls."""
    samples = [r[offset:offset+4] for r in rows]
    prev = samples[0][0]
    by_thread, by_process = [], []
    for p0, t0, t1, p1 in samples:
        b1.check(0 <= prev <= p0 <= p1 and 0 <= t0 <= t1 and t1-t0 <= p1-p0,
                 "invalid fault counters or overlap")
        by_thread.append(t1-t0)
        by_process.append(p1-p0)
        prev = p1
    span = samples[-1][-1] - samples[0][0]
    return dict(process_span=span, process_inside_brackets=sum(by_process),
                process_between_brackets=span-sum(by_process),
                thread_inside_brackets=sum(by_thread), thread_first=by_thread[0],
                thread_tail=by_thread[-1], thread_full_histogram=dict(Counter(by_thread[:-1])),
                process_full_histogram=dict(Counter(by_process[:-1])))


def split_faults(rows, major=False):
    """Thread-only partitions, plus an outer process interval and empty control."""
    offset = 4 if major else 0
    result = faults(rows, offset)
    values = {k: [] for k in ("empty", "before_contiguous", "inside_contiguous", "after_contiguous")}
    for row in rows:
        t0, t1 = row[offset+1:offset+3]
        inner = 12 if major else 10
        a, b = row[inner:inner+2]
        empty = row[15 if major else 14]
        check = 0 <= empty <= t0 <= a <= b <= t1
        b1.check(check and row[8] == 1, "missing, multiple or nonmonotone nested call")
        for key, n in zip(values, (t0-empty, a-t0, b-a, t1-b)):
            values[key].append(n)
    result["thread_by_stage"] = {
        key: dict(total=sum(items), first=items[0], tail=items[-1], full_histogram=dict(Counter(items[:-1])))
        for key, items in values.items()}
    return result


def reduce_probe(original, raw, wire, proof, arm):
    if raw is None:
        return original(None, wire, proof, arm)
    b1.check(isinstance(raw, bytes) and 0 < len(raw) <= 131072 and raw.endswith(b"\n"),
             "bad fault slice")
    stripped, data = [], []
    for line in raw.split(b"\n")[:-1]:
        fields = line.split(b",")
        b1.check(len(fields) == 22 and all(f.isdigit() and len(f) <= 10 and int(f) < 2**31
                                          for f in fields[6:]), "invalid fault row")
        stripped.append(b",".join(fields[:6]))
        if fields[3] in (b"122960", b"65616"):
            b1.check(fields[15] == fields[3], "contiguous call size differs")
            data.append(list(map(int, fields[6:])))
    result = original(b"\n".join(stripped)+b"\n", wire, proof, arm)
    b1.check(len(data) == 137, "incomplete data-call coverage")
    return dict(result, minor=split_faults(data), major=split_faults(data, True))


def load(provider):
    for name, sha in PINS.items():
        b1.check(digest(provider / name) == sha, "unexpected private harness revision")
    spec = importlib.util.spec_from_file_location("diag", provider / "aead-diag.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for path, sha in mod.PINS.items():
        b1.check(digest(path) == sha, "changed K5 dependency")
    return mod


def build(diag, output):
    b1.check(not output.exists() and not output.is_symlink(), "output exists")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        binary = Path(tmp) / "probe.so"
        subprocess.run([diag.CC, *FLAGS, SRC, "-ldl", "-o", binary], check=True)
        elf = subprocess.check_output(["readelf", "-h", binary], text=True)
        b1.check("ARM" in elf and "soft-float ABI" in elf, "unexpected probe ABI")
        os.link(binary, output)
    print(digest(output))


def run(diag, probe, expected_sha, paired):
    b1.check(probe.is_file() and not probe.is_symlink() and digest(probe) == expected_sha,
             "wrong B1 observer")
    m = b1.harness(diag.HERE)
    pre, d = m.pre, m.d
    original = diag.REDUCER["reduce_timing"]
    diag.REDUCER["reduce_timing"] = lambda *a: reduce_probe(original, *a)
    plan = diag.plan() if paired else [row for row in diag.plan() if row["timing"] and row["replica"] == 1]
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(sig, lambda *_: d.CANCEL.set())
    tools = {name: diag.HERE / name for name in ("serve-k5", "serve-software", "serve-afalg")}
    tools.update({"serve-aead": diag.EXE, "aead-timing.so": probe})
    for arm in ("software", "afalg"):
        tools["serve-aead-" + arm] = diag.HERE / ("aead-diag-" + arm)
    pre.isolate.TOOLS.update(tools)
    d.FILES.clear()
    d.FILES["wire-size"] = 16
    with (pre.base.LAB / "idle.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for directory in (pre.base.LAB, pre.k5.PRIOR, pre.BENCH, diag.HERE, diag.OUT / "r4-smb-campaign"):
            b1.check(not list(directory.glob("*/scope.private.json")), "unclosed prior scope")
        b1.check(not list(diag.HERE.glob("*/*/trace.private.json")), "unclosed prior trace")
        references = m.free.recheck_preflight()
        route = json.loads(subprocess.check_output(["ip", "-j", "route", "get", pre.lab.HOST], timeout=5))[0]
        peer = str(ipaddress.IPv4Address(route["prefsrc"]))
        vector, sample = pre.baseline()
        batch = Path(tempfile.mkdtemp(dir=diag.HERE, prefix="b1-probe-"))
        sources = list(diag.PINS) + [diag.EXE, Path(__file__), Path(b1.__file__), Path(m.__file__),
                  diag.HERE / "aead-diag.py", diag.HERE / "aead-diag-reduce.py", pre.SOURCES / "counterproof.py", SRC]
        pre.lab.save(batch / "run.json", dict(plan=plan, proofs=references, probe_sha256=expected_sha,
                     flags=FLAGS, hashes={p.name: digest(p) for p in sources}))
        print(batch.name, flush=True)
        try:
            state = pre.isolate.create(batch)
            rows = []
            for index, row in enumerate(plan, 1):
                b1.check(not d.CANCEL.wait(3), "interrupted")
                current = diag.one(pre, batch, state, vector, sample, peer, index, row)
                rows.append(current)
                if current["aead"]:
                    print(json.dumps(current["aead"]["minor"]), flush=True)
            comparison = diag.REDUCER["comparison"](rows) if paired else dict(observer_on_minus_off=None)
            pre.lab.save(batch / "comparison.json", dict(windows=rows, **comparison))
        finally:
            pre.isolate.cleanup(batch)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-dir", required=True, type=Path)
    parser.add_argument("--probe", required=True, type=Path)
    parser.add_argument("--sha256")
    parser.add_argument("--paired", action="store_true", help="eight cases including probe-off controls")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--build", action="store_true")
    action.add_argument("--run", action="store_true")
    args = parser.parse_args()
    diag = load(args.provider_dir.resolve())
    if args.build:
        build(diag, args.probe)
    elif args.run:
        run(diag, args.probe, args.sha256, args.paired)
    else:
        print(json.dumps(dict(dry_run=True, paired=args.paired, cases=8 if args.paired else 2)))
