"""Attest the final historical exchange by Git ID. Never synthesize missing providers."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess as sp

SOURCE = "138d4fc84636ec1a53ae347e3f36a475d4835ae0"
PREVIOUS = "f5d0fb125865539cc2de4867d8305f29dbcf39e2"
PATH = "tools/smb-datapath/"
PRE = PATH+"qualification-8m/sim06"
REPORT = "docs/evidence/v1.91-rc1/smb-closure-results.md"


def git(*args):
    return sp.check_output(["git", *args], cwd=Path(__file__).parent)


def check(ok, path):
    if not ok:
        raise ValueError(f"exchange mismatch at {path}")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    old = git("rev-parse", PREVIOUS+":"+PRE)
    check(old == git("rev-parse", SOURCE+":"+PRE), PRE)
    batches = {}
    counts = Counter()
    for part in ("closure", "p1"):
        entries = git("ls-tree", "--full-tree", "-r", "--name-only", SOURCE, "--", PATH+part+"/sim06").decode()
        for path in sorted(entries.splitlines()):
            if not path.endswith("/manifest.json"):
                continue
            raw = git("show", SOURCE+":"+path)
            manifest = json.loads(raw)
            batch = manifest["batch_id"]
            folder = path.rsplit("/", 1)[0]
            check(batch == folder.split("/")[-1] and batch not in batches, path)
            check(manifest["fit_allowed"] is False, path)
            check(set(manifest["file_hashes"]) == {"tcp.jsonl", "windows.jsonl"}, path)
            for name, digest in manifest["file_hashes"].items():
                data = git("show", SOURCE+":"+folder+"/"+name)
                check(sha(data) == digest, folder+"/"+name)
                counts["files"] += 1
                rows = [json.loads(line) for line in data.splitlines()]
                if name == "tcp.jsonl":
                    counts["tcp"] += len(rows)
                    continue
                for item in rows:
                    counts[item["status"]] += 1
                    if batch.startswith("closure-h-compare"):
                        check(item["provider"] is None, batch)
                    if batch.startswith("closure-h-proof"):
                        check(item["provider"] == "cesa" and item["provider_evidence"] == "trace_and_wire", batch)
            batches[batch] = sha(raw)
    check(len(batches) == 26 and counts == dict(success=100, interrupted=2, tcp=153, files=52), (len(batches), counts))
    return dict(source=SOURCE, fit_allowed=False, prior_tree=old.decode().strip(),
                report_sha256=sha(git("show", SOURCE+":"+REPORT)), counts=counts, manifests=batches)


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2, sort_keys=True))
