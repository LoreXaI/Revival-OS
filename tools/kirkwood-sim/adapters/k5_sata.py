"""Read the SATA-only report at a full SHA without running code from that branch."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

from adapters.storage_roles import PCI,SOC
from dataset.rules import check, decode, unique

BASE="docs/evidence/v1.91-rc1/sata-mv/"
REPORT="k5/results.json"


def audit(report):
    check(report["schema_version"]=="sata-k5-local-v1" and report["source_kind"]=="simulated",
          "expected functional SATA model")
    check(report["historic"]==dict(preserve_ok=480,clear_ok=448,clear_pending=32),"ACK controls")
    witness=report["search"]
    check(witness["shortest_responses"]==2 and witness["clear"]["status"]=="no_progress"
          and witness["preserve"]["retired"]==2 and witness["clear"]["retired"]==1,
          "discriminator")
    profiles=unique((r["profile"],r) for r in report["profiles"])
    check(set(profiles)=={"r4_unbound","sata01_empty","sata01_active"},"profiles")
    for name,p in profiles.items():
        hosts=unique((h["controller_id"],h) for h in p["hosts"])
        check(set(hosts)=={PCI,SOC} and p["snapshots"]==64,"host set")
        check(p["order"]==([21,9] if name=="sata01_active" else [9]),"Orion order")
        for key,h in hosts.items():
            value=h["metrics"]
            if key==SOC and name=="r4_unbound":
                check(value is None and h["binding"]=="unbound","invented SoC measurements")
            elif key==SOC and name=="sata01_empty":
                check(not any(value.values()),"idle SoC activity")
            else:
                check(value["retired"]==value["issued"]==128 and value["actions"]==64
                      and sum(x["completed"] for x in value["per_port"])==128,"host totals")
    return dict(historic=report["historic"],shortest_responses=witness["shortest_responses"],
                profiles=report["profiles"],source_kind=report["source_kind"])


def read(revision,repo):
    check(re.fullmatch(r"[a-f0-9]{40}",revision),"full source revision")
    def blob(name):
        check(".." not in name and re.fullmatch(r"[a-z0-9_./]+",name),"source name")
        return subprocess.check_output(["git","-C",repo,"show",revision+":"+BASE+name])
    raw=blob(REPORT)
    data=decode(raw)
    for name,expected in data["sources"].items():
        check(sha256(blob(name)).hexdigest()==expected,"source digest "+name)
    return dict(commit=revision,path=BASE+REPORT,sha256=sha256(raw).hexdigest(),
                verified_sources=len(data["sources"]),**audit(data))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("revision")
    cli.add_argument("--repo",type=Path,default=Path.cwd())
    args=cli.parse_args()
    print(json.dumps(read(args.revision,args.repo),indent=2,sort_keys=True))
