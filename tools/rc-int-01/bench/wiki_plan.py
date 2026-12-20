"""Reproduce the offline G1 plan attachment from the frozen RC-INT-01 method."""
import argparse
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import tempfile
import matrix as m

HERE = m.HERE
TARGET = HERE.parents[2]/"wiki/docs/testing/evidence/rc-int-01/g1-v2"
SOURCE = "8966e39bed146a1a3cd49373a27c161a7f783408"


def attachment():
    lines = ["scenario\tstep\timage\tphase\tload\twindows\tactive_fixed_s\tsettle_s\twithout_fixed_duration\n"]
    hashes = {}
    totals = {}
    with tempfile.TemporaryDirectory() as work, redirect_stdout(StringIO()):
        for scenario in ("R0","ETH-H","R1"):
            root = Path(work)/scenario
            m.freeze(root,scenario)
            hashes[scenario] = m.sha((root/"manifest.json").read_bytes())
            groups = {}
            rows = json.loads((root/"plan.json").read_bytes())
            for row in rows:
                key = (scenario,row["step"],row["image"],row["phase"],row["load"])
                groups.setdefault(key,[]).append(row["window_s"])
            seconds = 0
            for key,spans in groups.items():
                settle = m.P["guard"]["settle_s"]*len(spans)
                active = sum(t or 0 for t in spans)
                seconds += active + settle
                line = (*key,len(spans),active,settle,spans.count(None))
                lines.append("\t".join(map(str,line))+"\n")
            totals[scenario] = dict(windows=len(rows),fixed_and_settle_s=seconds)
    tsv = "".join(lines).encode()
    report = dict(campaign=m.C,status="G1_proposed_not_authorized",source_kind="offline_plan",
                  base=m.P["source_base"],source_commit=SOURCE,source_path="tools/rc-int-01/bench",
                  policy_sha256=m.sha((HERE/"policy.json").read_bytes()),
                  generator_sha256=m.sha((HERE/"matrix.py").read_bytes()),
                  board="TS-419P+",scenarios=totals,plan_manifest_sha256=hashes,
                  units=dict(time="s",windows="count"),
                  scope="Alternative scenarios. OFF. S0 and S1 at 8 MiB external READ. S1 internal 120 KiB.",
                  limits="No physical data. Excludes undetermined durations, transitions and setup. Do not sum scenarios.",
                  transform="Group plan.json by step, image, phase and load. Sum non-null durations and settle.",
                  reproduce="From tools/rc-int-01/bench run python3 -B wiki_plan.py",
                  files={"plan.tsv":m.sha(tsv)})
    return {"plan.tsv":tsv,"manifest.json":(json.dumps(report,indent=2,sort_keys=True)+"\n").encode()}


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--create",action="store_true")
    args = cli.parse_args()
    files = attachment()
    if args.create:
        TARGET.mkdir(parents=True,exist_ok=False)
        for name,data in files.items():
            (TARGET/name).write_bytes(data)
    for name,data in files.items():
        m.need((TARGET/name).read_bytes()==data, "attachment drift")
        print(name,m.sha(data))
