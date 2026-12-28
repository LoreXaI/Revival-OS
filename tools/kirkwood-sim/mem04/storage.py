# SPDX-License-Identifier: GPL-3.0-or-later
"""MEM-04 offline ext4 replay. No boot, device access or private paths in report()."""

import itertools
import json
from hashlib import sha256
from pathlib import Path
from statistics import median

from sim07.guest.arm926 import require, sha

HERE = Path(__file__).resolve().parent
INITIAL = "25e8d1b2eb7d356dcc181fd8bc6ed892ba6108fef68da18e3db3a1b628afed6c"
SHIFT = "f4da6b46c5fd1f8a257c5bb4ca69d885afe63873aef0f983f138fb1264279230"
ORDER = "NSRDDRSN"
MEMORY = (
    "MemTotal",
    "MemFree",
    "MemAvailable",
    "Cached",
    "Active(file)",
    "Inactive(file)",
    "Dirty",
    "Writeback",
    "Slab",
    "SwapTotal",
)
NAMES = ("cold", "warm", "scan", "reuse", "tail")
STEPS = {
    "cold": (0, 0, 24),
    "warm": (0, 0, 24),
    "scan": (1, 0, 128),
    "reuse": (0, 0, 24),
    "tail": (1, 120, 8),
    "write": (2, 0, 8),
    "verify": (2, 0, 8),
}


def decode(text):
    lines = text.splitlines()
    require(
        not any(
            term in text
            for term in (
                "M4 FAIL",
                "panic",
                "I/O error",
                "EXT4-fs error",
                "Oops",
                "BUG:",
            )
        ),
        "guest error",
    )
    start = lines.index("M4 BOOT 6.12.119-arm926-md-lab armv5tejl")
    end = lines.index("M4 CLOSED")
    lines = lines[start + 1 : end]

    def edge():
        row = lines.pop(0).split()
        require(row[:2] == ["M4", "EDGE"] and len(row) == 6, "edge")
        cpu = lines.pop(0).split()
        dev = list(map(int, lines.pop(0).split()))
        require(cpu[0] == "cpu" and len(cpu) == 11 and len(dev) == 17, "stat")
        mem = {}
        while lines and not lines[0].startswith("M4 "):
            name, val, unit = lines.pop(0).split()
            require(unit == "kB" and name.endswith(":"), "meminfo")
            mem[name[:-1]] = int(val)
        return {
            "ns": int(row[2]),
            "pages": list(map(int, row[3:])),
            "cpu": list(map(int, cpu[1:])),
            "sdb": dev,
            "KiB": [mem[k] for k in MEMORY],
        }

    items = []
    for _ in range(48):
        r = lines.pop(0).split()
        s = lines.pop(0).split()
        require(
            r[:2] == ["M4", "ROW"] and len(r) == 12 and s[:2] == ["M4", "STEP"],
            "record",
        )
        items.append(
            {
                "trial": int(r[2]),
                "policy": r[3],
                "file": list(map(int, r[4:7])),
                "syncs": int(r[7]),
                "start_ns": int(r[8]),
                "end_ns": int(r[9]),
                "cpu_ns": int(r[10]),
                "last_io_ns": int(r[11]),
                "step_ns": list(map(int, s[2:])),
                "pre": edge(),
                "post": edge(),
            }
        )
    final = edge()
    require(not lines, "extra data")
    return {"phases": items, "final": final}


def extract(work):
    """Read the closed experiments in lab-results/mem-04/storage."""

    def read(path):
        return json.loads(path.read_bytes())

    shift = read(work / "shift/contrast.json")
    require(
        sha(work / "shift/storage.c") == shift["source"]
        and sha(work / "shift/STORAGE.md") == SHIFT,
        "shifted sources",
    )
    require(
        shift["initial"] == sha(work / "plan.json")
        and shift["contrast"] == sha(HERE / "storage/contrast.py")
        and shift["freeze"] == SHIFT,
        "contrast",
    )
    series = {}
    for order, folder in (("early", work), ("later", work / "later")):
        plan = read(folder / "plan.json")
        pins = plan["inputs"]
        require(
            plan["freeze"] == INITIAL
            and pins["source"]
            == (sha(HERE / "storage.c") if order == "early" else shift["source"])
            and pins["acquire"] == sha(HERE / "storage/acquire.py"),
            "pins",
        )
        for key in ("fs/init", "seeded.dtb", "root.ext4"):
            require(sha(folder / key) == pins[key], "media")
        boots = {}
        for mem in ("96", "192"):
            case = folder / mem
            start = read(case / "start.json")
            end = read(case / "end.json")
            require(
                start["mem_MiB"] == int(mem)
                and start["plan_sha256"] == sha(folder / "plan.json")
                and end["files"] == plan["files"]
                and start["start_ns"] < end["end_ns"],
                "chain",
            )
            for key, name in (
                ("start", "start.json"),
                ("console", "console.log"),
                ("disk", "scratch.ext4"),
                ("audit", "audit.log"),
            ):
                require(end[key + "_sha256"] == sha(case / name), "sealed " + key)
            boots[mem] = dict(
                decode((case / "console.log").read_text()),
                start=start,
                end=end,
                end_sha256=sha(case / "end.json"),
            )
        series[order] = {"plan": plan, "boots": boots}
    return {"memory_KiB": list(MEMORY), "shift": shift, "series": series}


def delta(pre, post):
    def changes(k):
        return [v - u for u, v in zip(pre[k], post[k], strict=True)]

    cpu = changes("cpu")
    dev = changes("sdb")
    require(
        all(
            v >= 0
            for v in [
                cpu[0],
                cpu[1],
                cpu[2],
                cpu[5],
                cpu[6],
                dev[0],
                dev[2],
                dev[4],
                dev[6],
                dev[15],
            ]
        ),
        "regressing counters",
    )
    return {
        "read_ops": dev[0],
        "read_B": 512 * dev[2],
        "write_B": 512 * dev[6],
        "flush": dev[15],
        "busy_ticks": sum(cpu[i] for i in (0, 1, 2, 5, 6, 7)),
        "irq_ticks": cpu[5],
        "softirq_ticks": cpu[6],
        "iowait_ticks": cpu[4],
    }


def phase(item, name, trial, policy):
    pre, post = item["pre"], item["post"]
    steps = item["step_ns"]
    size = STEPS[name][2]
    syncs = {"A": 8, "B": 1}.get(policy, 0)
    require(
        item["trial"] == trial
        and item["policy"] == policy
        and item["syncs"] == syncs
        and tuple(item["file"]) == STEPS[name],
        "schedule",
    )
    start = item["start_ns"]
    end = item["end_ns"]
    require(
        pre["ns"]
        <= start
        < item["last_io_ns"]
        <= sum(steps) + start
        <= end
        <= post["ns"]
        and item["cpu_ns"] > 0
        and len(steps) == size
        and min(steps) > 0,
        "duration",
    )
    if name in ("cold", "write", "verify", "scan"):
        require(pre["pages"][STEPS[name][0]] == 0, "not cold")
    return {
        **delta(pre, post),
        "elapsed_ns": end - start,
        "cpu_ns": item["cpu_ns"],
        "first_ns": steps[0],
        "max_ns": max(steps),
        "over500": sum(v >= 500000000 for v in steps),
        "drain_close_ns": end - item["last_io_ns"],
        "after_pages": post["pages"],
    }


def run(boot, early, mem):
    phases = boot["phases"]
    edges = [x[k] for x in phases for k in ("pre", "post")] + [boot["final"]]
    require(len(phases) == 48 and boot["final"]["pages"] == [0, 0, 0], "closure")
    require(
        all(
            0.8 * mem * 1024 < e["KiB"][0] <= mem * 1024
            and len(e["KiB"]) == len(MEMORY)
            and e["KiB"][-1] == 0
            and len(e["sdb"]) == 17
            and len(e["cpu"]) == 10
            and all(
                0 <= p <= n * 256 for p, n in zip(e["pages"], [24, 128, 8], strict=True)
            )
            for e in edges
        ),
        "RAM",
    )
    require(all(a["ns"] < b["ns"] for a, b in itertools.pairwise(edges)), "timeline")
    reads = []
    for i, policy in enumerate(ORDER):
        items = phases[5 * i : 5 * i + 5]
        order = NAMES if early else ("cold", "scan", "reuse", "warm", "tail")
        parts = {
            key: phase(item, key, i, policy if key == "scan" else "N")
            for key, item in zip(order, items, strict=True)
        }
        elapsed = sum(s["elapsed_ns"] for s in parts.values())
        whole = items[-1]["end_ns"] - items[0]["start_ns"]
        gaps = []
        prev = items[0]["start_ns"]
        for item in items:
            for stamp in itertools.accumulate(
                item["step_ns"], initial=item["start_ns"]
            ):
                if stamp != item["start_ns"]:
                    gaps.append(stamp - prev)
                    prev = stamp
        require(len(gaps) == 208 and min(gaps) > 0 and whole >= elapsed, "dose")
        ticks = delta(items[0]["pre"], items[-1]["post"])
        reads.append(
            {
                **ticks,
                "policy": policy,
                "phases": parts,
                "phase_ns": elapsed,
                "between_phases_ns": whole - elapsed,
                "phase_MiB_s": round(208e9 / elapsed, 4),
                "incl_probes_max_ns": max(gaps),
                "incl_probes_p95_ns": sorted(gaps)[197],
                "busy_ticks_MiB": round(ticks["busy_ticks"] / 208, 5),
                "elapsed_ns": whole,
                "MiB_s": round(208e9 / whole, 4),
                "cpu_ns": sum(s["cpu_ns"] for s in parts.values()),
                "max_ns": max(s["max_ns"] for s in parts.values()),
                "pauses_ge500": sum(s["over500"] for s in parts.values()),
                "post_scan_free_KiB": items[order.index("scan")]["post"]["KiB"][1],
            }
        )
    writes = []
    for i, policy in enumerate("ABBA"):
        item = phases[40 + i * 2]
        v = phase(phases[41 + i * 2], "verify", i, "V")
        writer = phase(item, "write", i, policy)
        require(writer["write_B"] >= 8 << 20 and v["read_B"] >= 8 << 20, "I/O coverage")
        writes.append(
            {
                "policy": policy,
                **writer,
                "verify_read_B": v["read_B"],
                "dirty_writeback_KiB": sum(item["post"]["KiB"][6:8]),
            }
        )
    return {
        "reads": reads,
        "writes": writes,
        "memtotal_KiB": edges[0]["KiB"][0],
        "max_observed_cached_KiB": max(e["KiB"][3] for e in edges),
        "final_KiB": dict(zip(MEMORY, edges[-1]["KiB"], strict=True)),
    }


def report(data):
    require(
        data["memory_KiB"] == list(MEMORY) and data["shift"]["freeze"] == SHIFT,
        "schema",
    )
    out = {}
    baseline = data["series"]["early"]["plan"]
    for order in ("early", "later"):
        plan = data["series"][order]["plan"]
        require(
            plan["freeze"] == INITIAL
            and plan["files"] == baseline["files"]
            and plan["inputs"]["source"]
            == (
                baseline["inputs"]["source"]
                if order == "early"
                else data["shift"]["source"]
            )
            and all(
                plan["inputs"][key] == baseline["inputs"][key]
                for key in (
                    "cc",
                    "dtb",
                    "kernel",
                    "system_arm",
                    "qemu",
                    "kconfig",
                    "acquire",
                )
            )
            and plan["machine"][-2:] == ["-nic", "none"],
            "source agreement",
        )
        for mem in ("96", "192"):
            boot = data["series"][order]["boots"][mem]
            require(
                boot["end"]["files"] == plan["files"]
                and boot["start"]["mem_MiB"] == int(mem)
                and boot["start"]["plan_sha256"]
                == sha256(
                    (json.dumps(plan, sort_keys=True, indent=2) + "\n").encode()
                ).hexdigest(),
                "receipt",
            )
            result = run(boot, order == "early", int(mem))
            rows = result["reads"]
            contrasts = []
            for j in (1, 2, 3, 4, 5, 6):
                a, b = rows[j], rows[0 if j < 4 else 7]
                p, q = a["phases"], b["phases"]
                contrasts.append(
                    {
                        "policy": a["policy"],
                        "trial": j,
                        "reference": 0 if j < 4 else 7,
                        "read_B": a["read_B"] - b["read_B"],
                        "cpu_ns": a["cpu_ns"] - b["cpu_ns"],
                        "busy_ticks": a["busy_ticks"] - b["busy_ticks"],
                        "elapsed_ns": a["elapsed_ns"] - b["elapsed_ns"],
                        "phase_ns": a["phase_ns"] - b["phase_ns"],
                        "tail_read_B": p["tail"]["read_B"] - q["tail"]["read_B"],
                        "reuse_read_B": p["reuse"]["read_B"] - q["reuse"]["read_B"],
                        "scan_ops": p["scan"]["read_ops"] - q["scan"]["read_ops"],
                    }
                )
            result["contrasts"] = contrasts
            result["meets_all"] = {
                k: all(
                    c["read_B"] < 0
                    and c["reuse_read_B"] < 0
                    and all(
                        c[m] <= 0
                        for m in ("cpu_ns", "busy_ticks", "elapsed_ns", "phase_ns")
                    )
                    for c in contrasts
                    if c["policy"] == k
                )
                for k in "SRD"
            }
            result["median_write_ns"] = {
                k: median(w["elapsed_ns"] for w in result["writes"] if w["policy"] == k)
                for k in "AB"
            }
            out[order + "-" + mem] = result
    return {"fit_allowed": False, "dose_MiB": 208, "runs": out}
