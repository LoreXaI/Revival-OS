# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the QK probes from their plain event files. No device or guest access."""
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re

PINS = {
    "probe5": "da171149c90127409f8fc51abe9fd842b4cec12254974bdbeedb67f7a68c914b",
    "probe6": "acc53e2733f6d882ae8b8ea3ebd7f3964705f613e9b263b9af6ec099b529b146",
}
SCRIPTS = {
    "probe5": "562d944ddcef445dc0a8b8392b6507cdc6c5d093f296f41e7b1ef00f45e98318",
    "probe6": "183921740a800f5a491ccf2eb3a8c98f3462a7468497982d3267247c3c41dd4d",
}
SCENARIOS = {
    "probe5": "fresh both_active BOTH_VERIFIED",
    "probe6": ("fresh first single_use fresh maintenance fresh raid_check fresh raid_activity "
               "fresh replacement fresh uncertain fresh deadline fresh silent_change "
               "rediscovered natural_io TRANSITIONS_VERIFIED")
}
REUSES = {"first", "silent_change"}
SCRIPT_HASH = "f09a67a1f0949d34c19ed9a4505db0cfd4886563bb67f61521d3681efdae66e9"
SMART_HASH = "1d9cc2266d8a2d18762fe56203d4b74886daf80a06ce39257b63164031e68a4a"
TRACE = re.compile(r"QKS ([0-9]+)\.([0-9]{2}) ([1-9][0-9]*) (thermal|sample) (.+)")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def groups(raw, probe):
    rows = []
    lines = raw.decode("ascii").splitlines()
    require(raw.endswith(b"\n") and lines, "incomplete trace")
    labels = SCENARIOS[probe].split()
    require(lines[-1] == labels[-1], "missing final assertions")
    previous, seen = -1, set()
    for line in lines[:-1]:
        if not line.startswith("QKS "):
            rows.append((line, []))
            continue
        found = TRACE.fullmatch(line)
        require(rows and found, "trace syntax")
        sec, frac, pid, role, op = found.groups()
        cs = int(sec)*100 + int(frac)
        label, events = rows[-1]
        require(cs >= previous and role == ("sample" if label == "fresh" else "thermal"), "clock or role")
        if not events:
            require(pid not in seen, "ambiguous process")
            seen.add(pid)
            current = pid
        require(pid == current, "process changed")
        previous = cs
        events.append((cs, op))
    require([label for label, _ in rows] == labels[:-1], "scenario order")
    return rows


def expected(case, stamp, spinning_stamp):
    ops = ["begin", "admitted"]
    if case in REUSES:
        return ops + [f"reuse {stamp}"]
    for i in (0,1):
        if case == "both_active" or (case, i) in {("rediscovered",0), ("natural_io",1)}:
            ops += [f"power {i} 0", f"smart {i} 0", f"disk {i} spinning {stamp} acquired"]
        elif case == "natural_io" and i == 0:
            ops.append(f"disk 0 spinning {spinning_stamp} not-due")
        elif case == "uncertain" and i == 0:
            ops.append("disk 0 host-suspended null power-unknown")
        else:
            if case in ("fresh","deadline","rediscovered") or (case == "replacement" and i == 0):
                ops.append(f"power {i} 90")
            ops.append(f"disk {i} standby null standby")
    return ops + [f"submit {stamp}"]


def check(raw, probe):
    calls = groups(raw,probe)
    fresh = spin = None
    used = set()
    results = []
    count = {"power":0, "smart":0, "submit":0, "reuse":0}
    for case, events in calls:
        require(len(events) >= 3, case+" incomplete")
        times, ops = zip(*events)
        mark = ops[-1].split()
        require(len(mark) == 2 and mark[-1].isdecimal(), case+" terminal")
        stamp = int(mark[-1])
        require(list(ops) == expected(case, stamp, spin), case+" command or status")
        for op in ops:
            name = op.split()[0]
            if name in count:
                count[name] += 1
        if case in REUSES:
            require(stamp == fresh and stamp not in used, case+" stale or duplicate reuse")
            require(0 <= times[1]//100-stamp <= times[-1]//100-stamp < 35, case+" age")
            used.add(stamp)
        else:
            # uptime is sampled just after 'admitted', before the next traced operation.
            require(times[1]//100 <= stamp <= times[2]//100, case+" input uptime")
            if case == "fresh":
                fresh = stamp
            if case == "rediscovered":
                spin = stamp
            if case == "deadline":
                require(stamp - fresh >= 35, "early deadline")
            if case in ("single_use","maintenance","raid_check","raid_activity","replacement","uncertain"):
                require(0 <= stamp-fresh < 15, "native power cache age")
        results.append(dict(case=case, terminal=mark[0], input_s=stamp,
                            thermal_span_cs=times[-1]-times[0] if case != "fresh" else None,
                            power=[op.split()[1]+":"+op.split()[2] for op in ops if op.startswith("power ")],
                            smart=[int(op.split()[1]) for op in ops if op.startswith("smart ")],
                            disks=[op[5:] for op in ops if op.startswith("disk ")]))
    rows = {name:dict((op,t) for t,op in es) for name,es in calls}
    if probe == "probe6":
        # Last 'fresh' ends before the synthetic wake. Guest requests sleeps
        # of 28 and 30 s. No timestamp marks the actual state changes.
        f = calls[-4][1]
        before = f[-1][0]
        silent = rows["silent_change"]
        found = rows["rediscovered"]
        t = found["power 0 0"]
        reuse = calls[-3][1][-1][0]
        require(silent["begin"]-before >= 2800 and found["begin"]-reuse >= 3000, "pause coverage")
        delays = dict(
            silent_power_return_gap_cs=t-rows["fresh"]["power 0 90"],
            silent_reuse_to_power_return_cs=t-reuse,
            silent_reuse_to_smart_return_cs=found["smart 0 0"]-reuse,
            silent_wake_to_power_bounds_cs=[t-silent["begin"]-1,t-before+1],
            silent_wake_to_power_if_sleep28_complete_cs=[t-silent["begin"]-1+2800,t-before+1],
            next_member_io_to_power_bounds_cs=[rows["natural_io"]["power 1 0"]-rows["natural_io"]["begin"]-1,
                                               rows["natural_io"]["power 1 0"]-calls[-2][1][-1][0]+1],
            deadline_delta_stamp_s=results[-5]["input_s"]-results[-6]["input_s"])
    else:
        delays = dict(both_io_to_power_bounds_cs=[
            [rows["both_active"][f"power {i} 0"]-rows["both_active"]["begin"]-1,
             rows["both_active"][f"power {i} 0"]-calls[0][1][-1][0]+1] for i in (0,1)])
    return {"calls":len(calls), "counts":count, "cases":results, "delays":delays}


def audit(root, full, public=False):
    report = {"schema":"sys01-qk-sata-transition-audit-v1","clock":"guest /proc/uptime 10ms",
              "physical":False, "fit_allowed":False, "ttl_at_reuse_s":35, "probes":{}}
    for probe, pin in PINS.items():
        raw = (root/(probe+".txt") if public else root/probe/"events").read_bytes()
        item = check(raw,probe)
        require(sha256(raw).hexdigest() == pin, probe+" trace digest")
        if full:
            folder = root/("input-"+probe)
            pins = json.loads((folder/"pins.json").read_text())
            for i,(name,sha) in enumerate((("/usr/sbin/revival-storage-health",SCRIPT_HASH),
                                           ("/usr/sbin/smartctl",SMART_HASH),("/qk-init",SCRIPTS[probe]))):
                require(sha256((folder/f"file{i}").read_bytes()).hexdigest() == pins[name] == sha, name)
            console = (root/probe/"console").read_bytes().splitlines()
            start = console.index(b"START")
            expected_console = [("reuse " if x in REUSES else "full ")+x for x in SCENARIOS[probe].split()[:-1]]
            require(console[start+1:start+2+len(expected_console)] ==
                    [x.encode() for x in expected_console+["QK_IDLE_DONE"]], "console")
        report["probes"][probe] = {"events_sha256":pin, **item}
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("--public", action="store_true", help="use flat .txt attachments")
    parser.add_argument("--full",action="store_true",help="also verify local guest inputs and console sequence")
    args = parser.parse_args()
    print(json.dumps(audit(args.root,args.full,args.public), sort_keys=True, indent=2))
