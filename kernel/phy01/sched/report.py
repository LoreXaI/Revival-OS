"""Recheck the three guest runs, configuration and MD scheduling observations."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
from statistics import median
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import reduce
from reduce import require

KEYS = """SCHED_INFO SCHEDSTATS TASK_DELAY_ACCT TASKSTATS IRQ_TIME_ACCOUNTING
VIRT_CPU_ACCOUNTING PREEMPT PREEMPT_VOLUNTARY PREEMPT_NONE TICK_CPU_ACCOUNTING
PROC_FS HZ HZ_PERIODIC SMP""".split()
PROFILE = Path(__file__).with_name("sched-v1.json")
SCHEMA_PIN = "624b45f704d056f8e99538c50266fe05a6ead957d0f207ee6806ea5bcc1d0bfb"
DIAG_PIN = "1a73dbb3394d96055ca1e672210accfeea64388e66f538c229c3311bb5a38e05"
POINTS = {"md_speed": 6, "md_wait_enter": 7, "md_wait_exit": 8}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def config(path):
    pairs = dict(re.findall(r"^CONFIG_(\w+)=(.*)$", path.read_text(), re.M))
    return {key: pairs.get(key, "n") for key in KEYS}


def audit(lab, out):
    obj = lab / "eth-06/a/napi96/a/obj"
    kit = lab / "phy-01-diag"
    sim = lab / "sim-08"
    h3 = obj / ".config"
    guest = sim / "config-arm926"
    require(digest(h3) == digest(kit / "target/.config") ==
            "e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06", "96")
    require(digest(guest) == digest(kit / "qemu/.config") ==
            "da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019", "guest")
    baseline = config(h3)
    require(baseline == config(guest) == config(obj / "include/config/auto.conf"), "auto.conf")
    header = (obj / "include/generated/autoconf.h").read_text()
    for name, value in baseline.items():
        m = re.search(r"^#define CONFIG_" + name + r" (\S+)$", header, re.M)
        require((m[1] if m else "n") == ("1" if value == "y" else value), name)
    for target in (obj, kit / "target"):
        symbols = {line.split()[-1] for line in (target / "System.map").read_text().splitlines()}
        require({"proc_interrupts_init", "proc_softirqs_init", "proc_stat_init",
                 "single_task_running"} <= symbols and "proc_pid_schedstat" not in symbols, "proc")
    witness = json.loads((lab / "phy-01/physical/preflight-nas-01.json").read_text())
    require(witness["kernel_notes_sha256"] == digest(obj.parent / "notes"), "96 boot identity")
    extra = config(out / "config-plus")
    require(extra == dict(baseline, SCHED_INFO="y", SCHEDSTATS="y"), "plus")
    return dict(h3_96=digest(h3), kernel_notes_96=witness["kernel_notes_sha256"],
                guest=digest(guest), common=baseline, guest_plus=digest(out / "config-plus"),
                guest_plus_enabled=["SCHED_INFO", "SCHEDSTATS"])


def proc(root, plus):
    rows = (root / "cost.bin").read_text().splitlines()
    head = rows.pop(0).split()
    if plus:
        require(head[:2] == ["schedstat", "present"] and len(head) == 5
                and int(head[2]) > 0 and int(head[3]) >= 0 and int(head[4]) > 0, "schedstat")
    else:
        require(head == ["schedstat", "absent", "ENOENT"], "expected ENOENT")
    edges = []
    for edge in ("before", "after"):
        text = (root / ("native-" + edge + ".bin")).read_text()
        for key in ("interrupts", "softirqs", "stat"):
            require("FILE /proc/" + key + "\n" in text, key)
        require("CPU0" in text and "NET_RX:" in text and "TIMER:" in text, "vectors")
        fields = {}
        for key in ("intr", "softirq", "ctxt", "voluntary_ctxt_switches", "nonvoluntary_ctxt_switches"):
            fields[key] = int(re.search("^" + key + r":?\s+(\d+)", text, re.M)[1])
        task = re.search(r"FILE /proc/\d+/schedstat\n(.+)", text)[1]
        sysctl = re.search(r"FILE /proc/sys/kernel/sched_schedstats\n(.+)", text)[1]
        require(bool(re.fullmatch(r"\d+ \d+ \d+", task)) if plus else task == "ABSENT", "pid")
        require(sysctl == ("0" if plus else "ABSENT"), "sysctl")
        edges.append(fields)
    delta = {k: edges[1][k] - v for k, v in edges[0].items()}
    require(min(delta.values()) >= 0 and min(delta["intr"], delta["softirq"]) > 0, "edges")
    groups = defaultdict(dict)
    for row in rows:
        kind, block, name, *data = row.split()
        n, size, wall, cpu = map(int, data)
        i = int(block)
        require(kind == "batch" and n == 128 and i not in groups[name] and
                (size == 0 if name == "null" else size > 0) and wall > 0 and cpu >= 0, row)
        groups[name][i] = (wall / 1000 / n, cpu / n, size / n)
    expected = {"null", "interrupts", "softirqs", "stat", "status"}
    require(set(groups) == (expected | {"schedstat"} if plus else expected), "groups")
    costs = {}
    for name, g in groups.items():
        require(set(g) == set(range(8)), name)
        costs[name] = {k: [round(f(v), 3) for f in (min, median, max)]
                       for k, v in zip(("wall_us", "cpu_us", "bytes"), zip(*g.values()))}
    return dict(schedstat=head[1:], sched_schedstats=sysctl,
                between_proc_snapshots=delta, min_median_max_per_read=costs)


def compare(rows):
    begin, = [(pid, x["minor"]) for _, pid, tag, x in rows if tag == "md_begin"]
    checks, samples = [], []
    for i, (_, pid, tag, x) in enumerate(rows):
        if tag in POINTS or tag == "md_sched":
            require((pid, x["minor"]) == begin, "MD thread")
            if tag in POINTS:
                checks.append((POINTS[tag], x.get("reason", 0)))
            else:
                require(len(checks) == len(samples) + 1 and
                        checks[-1] == (x["point"], x["reason"]) and x["flags"] < 4, "pair")
                samples.append((i, x))
    require(len(checks) == len(samples) > 1, "coverage")
    start, end = samples[0][0], samples[-1][0]
    switches = [x for _, _, tag, x in rows[start:end] if tag == "sched_switch"]
    out = [x for x in switches if x["prev"] == begin[0]]
    incoming = sum(x["next"] == begin[0] for x in switches)
    diff = {}
    for key in ("runtime", "delay", "nvcsw", "nivcsw", "pcount"):
        values = [x[key] if key in x else (x[key+"_hi"] << 32) | x[key+"_lo"] for _, x in samples]
        require(values == sorted(values), key)
        diff[key] = values[-1] - values[0]
    require(diff["nvcsw"] + diff["nivcsw"] == len(out) == incoming == diff["pcount"], "switches")
    return dict(snapshot_count=len(samples), span_ns=rows[end][0]-rows[start][0],
                sum_exec_runtime_delta_ns=diff["runtime"], run_delay_delta_ns=diff["delay"],
                nvcsw=diff["nvcsw"], nivcsw=diff["nivcsw"], pcount=diff["pcount"],
                switch_out=len(out), switch_in=incoming,
                outgoing_states=dict(Counter(x["state"] for x in out)),
                flags_by_point={p: dict(Counter(x["flags"] for _, x in samples if x["point"] == p))
                                for p in POINTS.values()})


def timelines(rows, plus):
    # Bounds are both on the same thread. Reject ambiguous switch or wake sequences.
    indices = [i for i, (_, _, tag, _) in enumerate(rows)
               if (tag == "md_sched" if plus else tag in POINTS)]
    start, end = indices[0], indices[-1]
    pid = rows[start][1]
    resume = rows[start][0]
    blocked = ready = on = switches = current_wakes = 0
    away = wake = None
    for ns, current, tag, x in rows[start:end]:
        if tag == "sched_switch" and x["prev"] == pid:
            require(away is None, "duplicate exit")
            on += ns - resume
            away = ns
            state = x["state"]
        elif tag == "sched_wake" and x["task"] == pid:
            # ttwu_do_wakeup can set current RUNNING before it switches out.
            if away is None:
                require(current == pid, "wake outside thread span")
                current_wakes += 1
                continue
            require(wake is None, "ambiguous wake")
            wake = ns
        elif tag == "sched_switch" and x["next"] == pid:
            require(away is not None and bool(state) == (wake is not None), "unpaired switch")
            if wake is not None:
                blocked += wake - away
                ready += ns - wake
            else:
                ready += ns - away
            switches += 1
            away = wake = None
            resume = ns
    require(away is None and switches, "incomplete switch")
    on += rows[end][0] - resume
    require(blocked + ready + on == rows[end][0] - rows[start][0], "span")
    return dict(pairs=switches, blocked_ns=blocked, ready_ns=ready, on_cpu_span_ns=on,
                wakes_while_current=current_wakes)


def trace(data, plus, image_pin):
    require(digest(PROFILE) == SCHEMA_PIN, "schema digest")
    profile = json.loads(PROFILE.read_text())
    require(image_pin == (profile["image_sha256"] if plus else DIAG_PIN), "image digest")
    with patch.dict(reduce.SCHEMA, profile["extra"] if plus else {}):
        meta, rows = reduce.decode(data, 80, 0)
    require(bool(meta["counts"].get("md_sched")) == plus, "extension")
    md = reduce.md(rows)
    require(len(md["arrays"]) == 1 and md["checked"] and not md["unanchored"], "MD")
    waits = md.pop("waits")
    md["closed_by_reason"] = dict(Counter(x["reason"] for x in waits))
    md["first_ready_ns"] = [x["first_ready_ns"] for x in waits]
    md["s7"] = timelines(rows, plus)
    if plus:
        md["checkpoints"] = compare(rows)
    return dict(header=meta, md=md)


def report(lab, out):
    results = {"config": audit(lab, out)}
    images = {"native": lab / "sim-08/native.img", "diag": lab / "phy-01-diag/qemu/zImage",
              "plus": out / "plus.img"}
    require(digest(images["native"]) == "2f02f1d6669d77441fa6b2d8417f7cb2d02835d1305483843ece68de7ba17072", "native")
    for mode, image in images.items():
        root = out / mode
        log = (out / (mode + ".log")).read_text().splitlines()
        require(image.name + " " + digest(image) in log, "boot image")
        console = (root / "console").read_text()
        require("PASS-SCHED" in console.splitlines() and "System halted instead" in console, mode)
        result = proc(root, mode == "plus")
        result["image_sha256"] = digest(image)
        if mode != "native":
            require("mdadm: stopped /dev/md0" in console, "stop")
            result["check"] = trace((root / "check.bin").read_bytes(), mode == "plus", digest(image))
        results[mode] = result
    return results


if __name__ == "__main__":
    print(json.dumps(report(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, sort_keys=True))
