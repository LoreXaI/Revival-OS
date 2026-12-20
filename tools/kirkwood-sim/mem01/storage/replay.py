"""Reproduce the exact previous storage control using the verified, unchanged Git blobs."""
from hashlib import sha256
import json
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


REV = "610c292ea8ada622f184970c5bdf1729f4715460"
ROOT = "docs/evidence/v1.91-rc1/sata-mv/k6/"
PINS = {
    "arbiter.py": "c00845706ef4bc57f787cf7e8c73cd5e9273851dedd33d7d4bd1737c754a990d",
    "ml03/study.py": "805863497c23790be84256eb9155ecd02ad1c15f4b784a1def0682f7c5648aee",
    "ml03/results.json": "b4127b6917f285dafecaf209c224af34c835558cb0864f5eb94ea0817faf2232",
}
RAW = "05f56e3977bfcce5495a355f822f29d1264bc410cd6c4a1cd128a92cbcbd5ce1"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def pinned(repo, filename):
    data = subprocess.check_output(["git", "-C", repo, "show", f"{REV}:{ROOT}{filename}"])
    check(sha256(data).hexdigest() == PINS[filename], "source drift")
    return data


def arbiter(repo):
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp)/"arbiter.py"
        src.write_bytes(pinned(repo, "arbiter.py"))
        return runpy.run_path(str(src))["Arbiter"]


def replay(repo, out):
    out.mkdir(parents=True, exist_ok=False)
    for name in PINS:
        dest = out/name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(pinned(repo, name))
    raw = out/"runs.jsonl"
    observed = subprocess.check_output([sys.executable, "-B", out/"ml03/study.py", raw])
    check(sha256(raw.read_bytes()).hexdigest() == RAW, "data changed")
    check(observed == (out/"ml03/results.json").read_bytes(), "summary changed")
    summary = json.loads(observed)
    totals = {k:sum(item["loan"][k] for item in summary["comparisons"].values())
              for k in ("dominates","peak_live_more")}
    check((summary["runs"],totals["dominates"],totals["peak_live_more"]) == (512,64,32),
          "historical outcomes")
    print(json.dumps(dict(git=REV, runs=summary["runs"], raw=RAW, **totals),sort_keys=True))


if __name__=="__main__":
    replay(Path(sys.argv[1]),Path(sys.argv[2]))
