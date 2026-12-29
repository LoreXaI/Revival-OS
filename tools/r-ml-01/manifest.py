"""Seal the public extracts once, retaining private input provenance."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from score import dump


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def manifest(out,root,result,exclusions):
    files=sorted(out.iterdir())
    if (out/"manifest.json").exists() or (out/"SHA256SUMS.txt").exists():
        raise ValueError("use a new version")
    records=load(out/"samples.json")+load(out/"trace.json")+load(out/"creative.json")+load(out/"distance.json")
    extra=load(out/"block_samples.json")+load(out/"pool_samples.json")+load(out/"matched_samples.json")
    controls=load(out/"controls.json")["runs"]
    src=Path(__file__).resolve().parent
    code=subprocess.check_output(["git","log","-1","--format=%H","--","."],cwd=src,text=True).strip()
    if subprocess.check_output(["git","status","--porcelain","--","."],cwd=src):
        raise ValueError("uncommitted sources")
    records=[dict(session=r["name"],receipts=r["sha256"],size_sectors=r["size"],
                  phases=len(r["cells"])) for r in records]
    omitted={}
    for name in exclusions:
        omitted[name]={p.name:digest(p) for p in (root/name).iterdir() if p.is_file()}
    dump(out/"manifest.json",dict(topic="r-ml-01",version=out.name,campaign="R-ML-01",
        conditions="QEMU ARM926 UP Linux 6.12.119 256 MiB PREEMPT_NONE HZ100, two synthetic RAID1 members 1.0, D4, 130944 logical sectors per performance check, timing under TCG",
        units="Guest ns, ms in reductions, ticks at 100 Hz, 512-byte sectors, 64 KiB logical MD slots unless specified as 128 or 256, 128 KiB deliveries",
        result=result,
        limits="Short reversed blocks, open journal history, shared inode. No physical or protocol validation of these policies. Separate observational physical totals. Same-count comparisons are observational. Console files private.",
        sources=dict(code=code,protocol="7891402dfea43d2a00f36c5df7e34677295455c1",
                     base="0efa96ce17ba063ffcb97576b12ccda0a46c885c",
                     path="tools/r-ml-01",source_sha256={p.name:digest(p) for p in src.iterdir() if p.is_file()},
                     sessions=records,
                     extra=[dict(session=r["name"],receipts=r["hash"],
                                 phases=sum(row[0]=="POINT" for row in r["points"])) for r in extra],
                     checks=[dict(session=r["name"],admitted=r["admitted"],
                                  receipts=r.get("hash",r.get("sha256"))) for r in controls],
                     excluded=omitted),
        attachments={p.name:digest(p) for p in files},
        reproduce=["cd tools/r-ml-01","E=../../wiki/docs/testing/evidence/r-ml-01/"+out.name,
                   '(cd "$E" && sha256sum --quiet -c SHA256SUMS.txt)',
                   'python3 -B score.py replay "$E"',
                   'python3 -B learn.py "$E/train.csv" | cmp - "$E/choice.json"',
                   'python3 -B timing.py "$E/samples.json" | cmp - "$E/timing.json"',
                   'python3 -B witness.py "$E" | cmp - "$E/events.json"',
                   *"""python3 -B creative.py "$E" | cmp - "$E/pilot.json"
python3 -B distill.py "$E/samples.json" | cmp - "$E/distill.json"
python3 -B distance.py "$E" | cmp - "$E/links.json"
python3 -B physical.py "$E/physical.json" | cmp - "$E/physical.json"
python3 -B aggregate.py "$E" | cmp - "$E/aggregation.json"
python3 -B block_report.py "$E" | cmp - "$E/blocks.json"
python3 -B pieces.py | cmp - "$E/pieces.json"
python3 -B pool_report.py "$E" | cmp - "$E/pool.json"
python3 -B matched_report.py "$E" | cmp - "$E/matched.json"
""".strip().splitlines(),
                   'python3 -B -m unittest discover']))
    (out/"SHA256SUMS.txt").write_text("".join(
        digest(p)+"  "+p.name+"\n" for p in sorted(out.iterdir())))


if __name__=="__main__":
    manifest(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],sys.argv[4:])
