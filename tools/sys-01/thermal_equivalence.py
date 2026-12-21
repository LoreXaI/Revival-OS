# SPDX-License-Identifier: GPL-3.0-or-later
"""Check actuator decisions on synthetic data and freshness across archived QK boots."""
from collections import Counter
import json
from pathlib import Path
import runpy
import subprocess as sp
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
FAN = ROOT/"buildroot/thermal-autonomy"
BASE = "cf205050549800bd6593fad9b82eab1fc34fc8c7"
HERE = FAN/"stable"
NS = 10**9

# name, publication age, attribute age, power, disk temp, quiet time left,
# PIC status, SoC mC, expected requested fan level. No implicit clock advance.
CASES = """
normal 1 1 spinning 24 - normal 33000 low
redundant 18 210 spinning 24 - normal 33000 low
publication_limit 75 250 spinning 24 - normal 33000 low
publication_expired 76 250 spinning 24 - normal 33000 full
publication_future -1 1 spinning 24 - normal 33000 full
attribute_limit 1 300 spinning 24 - normal 33000 low
attribute_expired 1 301 spinning 24 - normal 33000 full
attribute_future 1 -1 spinning 24 - normal 33000 full
quiet 1 301 spinning 24 1 normal 33000 medium
quiet_limit 1 301 spinning 24 0 normal 33000 full
quiet_hot 1 301 spinning 35 1 normal 33000 full
quiet_unconfirmed 1 301 spinning 24 1 unknown 33000 full
standby_unknown 1 null standby null - normal 33000 medium
standby_cold 1 800 standby 24 - normal 33000 low
standby_hot 1 800 standby 41 - normal 33000 full
unknown_power 1 10 unknown 24 - normal 33000 full
hot_member 1 1 spinning 40 - normal 33000 full
pic_fault 1 1 spinning 24 - fault 33000 full
soc_hot 1 1 spinning 24 - normal 50000 full
soc_missing 1 1 spinning 24 - normal 0 full
""".strip()
RUN = r"""
set -eu
. "$1"
. "$2"
run=$PWD sys=$PWD/sys md=$PWD/sys/class/block/md0/md production=0
thermal_sample() { status=ok; reading=$mc; if [ "$mc" = 0 ]; then status=missing; fi; }
sample_chassis() { command_level=$1; }
while read -r name pub attr power temp quiet pic_fan mc expect; do
    fan_level=low fan_pending= fan_since=0 next_disk=0 next_disk_cache=0
    hdd0= hdd1= command_level=unset
    [ "$attr" = null ] || attr=$((1000-attr))
    [ "$quiet" = - ] || quiet=$((1000+quiet))
    printf '%s\n0 sdb 20 %s %s %s %s\n1 sdc 21 spinning 24 999 -\n' \
        "$((1000-pub))" "$power" "$temp" "$attr" "$quiet" >revival-storage-health/thermal
    adaptive_sample
    printf '%s %s %s %s\n' "$name" "$command_level" "$next_disk" "$next_disk_cache"
done <<'END'
""" + CASES + "\nEND\n"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def decisions():
    fixture = runpy.run_path(str(FAN/"test-fan-sensors.py"))["fixture"]
    raw = (HERE/"thermal-checkpoint.sh").read_text()
    function = raw[raw.index("adaptive_sample() {"):raw.index("\nprevious_ok=0")]
    require(function.count("</proc/uptime")==1, "clock source")
    script = function.replace("</proc/uptime", '<"$run/uptime"') + RUN
    expected = [[f[0], f[-1]] for f in map(str.split, CASES.splitlines())]
    with tempfile.TemporaryDirectory() as work:
        d = Path(work)
        fixture(d)
        (d/"uptime").write_text("1000.00 0.00\n")
        before = d/"original"
        source = HERE/"fan-sensors.sh"
        before.write_bytes(sp.check_output(["git","-C",ROOT,"show",BASE+":"+str(source.relative_to(ROOT))]))
        results = []
        for sensor in (before,source):
            r = sp.run(["busybox","sh","-s","--",sensor,HERE/"fan-policy.sh"],
                       input=script,cwd=d,capture_output=True,text=True,timeout=15,check=True)
            rows = [s.split() for s in r.stdout.splitlines()]
            require([v[:2] for v in rows] == expected, str(rows))
            results.append(rows)
        require(results[0] == results[1], "decisions or deadlines differ")
    return results[0]


def summarize(work):
    from eth06.observer.idle import reduce
    from integrated_lifetimes import CASES as BOOTS
    from sync_reduce import extract
    result = {}
    for case in BOOTS:
        opt = case.split("-")[1] in ("fan","both")
        folder = work/case
        row = extract(folder, "opt" if opt else "ref")
        cycles = reduce.analyze(folder,2047,True,fan_reads=opt)["cycles"]
        lo,hi = row["bounds_ns"]
        times = [lo,*row["pic_ns"],hi]
        gaps = [b-a for a,b in zip(times,times[1:])]
        require(min(gaps)>=0 and len(cycles)>40,case)
        lookups, outcomes = {}, {}
        for line in row["lines"]:
            tag,stamp,*body = line.split()
            if tag not in ("QKF","QKR"):
                continue
            t = int(stamp)
            target = lookups if tag=="QKF" else outcomes
            require(t not in target, "duplicate timestamp")
            target[t] = body
        decisions_in_window = []
        for t, state in outcomes.items():
            if not lo < t*NS <= hi:
                continue
            require(state==["ok"] and t in lookups, "unexpected fallback")
            pub,p0,s0,p1,s1 = lookups[t]
            require(0<=t-int(pub)<=75, "publication")
            for power,s in [(p0,s0),(p1,s1)]:
                if case.startswith("standby"):
                    require(power=="standby" and s=="null", "standby provenance")
                else:
                    require(power=="spinning" and 0<=t-int(s)<=300, "active provenance")
            decisions_in_window.append([t,int(pub),p0,s0,p1,s1])
        require(len(decisions_in_window)>30, "insufficient observations")
        result[case]=dict(lookups=decisions_in_window, markers_ns=[lo,hi], pic_actions_ns=times[1:-1],
                          max_pic_gap_with_edges_ns=max(gaps), max_completed_pic_process_ns=max(c[2] for c in cycles),
                          complete_cycles=len(cycles), source_sha256=row["source_digests"])
    return result


if __name__=="__main__":
    if len(sys.argv)>2:
        raise SystemExit("thermal_equivalence.py [QK_ARCHIVE]")
    data=dict(decisions=decisions(),fields=["case","command","next_disk","next_cache"],physical=False)
    if len(sys.argv)==2:
        data["boots"]=summarize(Path(sys.argv[1]))
    print(json.dumps(data,sort_keys=True,indent=2))
