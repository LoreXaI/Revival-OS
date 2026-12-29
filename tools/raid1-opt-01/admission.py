#!/usr/bin/env python3
"""Verify the third stop, including the distinct post-archive cleanup receipts."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

from custody import verify
from mixed import need
from settling import PLAN

PARENT = "09624a0356f07fc0566c85f96049f60e5c74dfeffa1d4006e315a734b3da8adf"
RELEASE = "ea060cfd75dde084a879387edf97929e7c2d0c6a13e75bcee9dc36e3b79f94bf"
PC = "3937837ab875733752b3b16c394395199a4c4bb58c2e76507bd2a5dadbcb970b"
SAMPLER = "ac9bb0d8e038d19f7e3f80e1b239b38aa18af7a63d09bcd7b404db276d5b6de6"


SURVEY = "27711b3049a0ab28d903b294f2725480bd313b455a36d1eb600cc300948d9577"


def collect(root):
    count = verify(root, PARENT)
    need(not (root / "events").exists() and not (root / (root.name + "-smb")).exists(), "unexpected start")
    gate = json.loads((root / "gate.json").read_bytes())
    need(gate["a_freeze_sha256"] == PLAN and gate["id"] == "raid1-opt-01-mixed96-03", "freeze")
    need(gate["plan"]["source_sha256"]["sample96.py"] == SAMPLER, "sampler")
    survey = (root.parent/"survey-before-2-05.json").read_bytes()
    need(sha256(survey).hexdigest() == SURVEY == gate["plan"]["after_sha256"], "survey")
    fields = json.loads(survey)["fields"]
    need(fields["thermal_before"] == fields["thermal_after"] and
         fields["boot"] == gate["plan"]["identity"], "same boot and thermal input")
    row = json.loads((root / "idle-before.jsonl").read_bytes())
    need(row["boot_sha256"] == gate["plan"]["identity"] and row["coherent"] and row["guard_verified"]
         and row["smb_nfs_connections"] == [0,0] and row["sync_action"] == "idle"
         and row["forced_shutdown"] == row["degraded"] == row["mismatch_cnt"] == row["ext4_errors"] == 0,
         "first idle")
    clock = json.loads((root / "idle-before.clock.json").read_bytes())
    result = json.loads((root / "result.json").read_bytes())
    need(result["state"] == "interrupted" and not result["remote_cleanup_verified"], "initial state")
    records = []
    for path, digest in ((root/"recovery.txt",result["passive_recovery_sha256"]),
                         (root.parent/"mixed96-03-prearm-release.txt",RELEASE),
                         (root.parent/"gvfs-release-03-held.txt",PC)):
        raw = path.read_bytes()
        need(sha256(raw).hexdigest() == digest, "external receipt")
        records.append(raw.decode("ascii").splitlines())
    need(records[2][-1] == "OBSERVED normal-release", "automount")
    return dict(survey_sha256=SURVEY, thermal=list(map(int,fields["thermal_after"].split())),
                survey_end_s=float(fields["uptime_end"].split()[0]),
                age_s=[m["age_s"] for m in row["members"]], pins=[PARENT, RELEASE, PC, PLAN, SAMPLER], files=count,
                first_uptime_s=[row["uptime"],row["uptime_end"]], health_age_s=row["health_age_s"],
                temperature_C=[m["temperature_c"] for m in row["members"]],
                sampling_rc=clock["rc"], stderr_lines=clock["stderr_lines"],
                host_duration_ns=clock["end_ns"]-clock["begin_ns"],
                recovery=records[:2], pc_release=records[2][-1])


def reduce(data):
    need(data["pins"] == [PARENT, RELEASE, PC, PLAN, SAMPLER] and data["files"] == 8,
         "provenance")
    need(data["sampling_rc"] == 55 and data["stderr_lines"] == 0, "pre-arm")
    need(data["pc_release"] == "OBSERVED normal-release", "pc")
    expected = ["sync_action idle", "sync_completed none", "sync_min 0", "sync_max max",
                "resync_start none", "sync_speed_min 1000 (system)", "sync_speed_max 200000 (system)",
                "degraded 0", "mismatch_cnt 0", "forced_shutdown 0", "errors_count 0",
                "sysfs 22 rw,relatime ro", "scope_processes_including_observer 1"]
    times = [data["survey_end_s"], *data["first_uptime_s"]]
    before, a, t0, b, t1 = data["thermal"]
    first = int(times[1])
    sampled = first - data["health_age_s"]
    need(data["survey_sha256"] == SURVEY and before <= times[0] < sampled <= first, "publication")
    need([first-n for n in data["age_s"]] == [a,b] and
         data["temperature_C"] == [t0,t1], "attributes")
    first, last = data["recovery"]
    need(last[-1] == "scope released", "scope")
    for record in (first, last[:-1]):
        need(record[1:-1] == expected, "idle")
        need(record[0].startswith("before ") and record[-1].startswith("after "), "edges")
        times.extend(float(record[i].split()[1]) for i in [0,-1])
    need(times == sorted(times), "order")
    return dict(first_thermal_publication_s=sampled, previous_publication_s=before,
                member_samples_s=[a,b], host_duration_s=data["host_duration_ns"]/1e9, timing_eligible=False,
                check_started=False, get_started=False, idle_return=True, cleanup_separate=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    p = cli.parse_args().source
    data = collect(p) if p.is_dir() else json.loads(p.read_bytes())["data"]
    print(json.dumps(dict(data=data,result=reduce(data)),indent=2,sort_keys=True))
