"""Publish the offline evidence subset from reconciled QK-01 receipts."""
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / "evidence"


def publish(target):
    inventory = json.loads((EVIDENCE / "files.json").read_bytes())
    files = {name: (EVIDENCE / name).read_bytes() for name in
             ("report.json", "comparison.json", "faults.json", "external.json", "files.json")}
    for name in files.keys() - {"files.json"}:
        if hashlib.sha256(files[name]).hexdigest() != inventory[name]:
            raise ValueError(f"unverified {name}")
    files["independent.json"] = (ROOT / "audit/independent.json").read_bytes()
    files["raw.sha256.txt"] = (ROOT / "audit/captures.sha256").read_bytes()
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}
    manifest = dict(topic="qk01", version="v1", campaign="QK-01", fit_allowed=False,
                    sources=dict(capture="4aa6ddcabd413523ff2b713011ee3bddb0f909bd",
                                 legacy_check="7df0657c1bd10c599ca8cd6da76fd75ac9aadfe5",
                                 folder="tools/kirkwood-sim/qk01", inventory="files.json",
                                 raw="raw.sha256.txt", independent="audit/independent.json"),
                    units="bytes, 512-byte sectors, host ns and model ns in distinct domains",
                    scope="ARM926 virtual members, H0 model, retrospective physical comparison only",
                    limits="Raw captures and images held separately. No NAS timing validation.",
                    transform="Byte copies of receipts, renamed raw inventory for offline text readers",
                    reproduce=["python3 -B report.py evidence", "python3 -B audit/export_wiki.py NEW_DIR"],
                    attachments=digests)
    files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    checks = "".join(f"{hashlib.sha256(data).hexdigest()}  {name}\n"
                     for name, data in sorted(files.items()))
    target.mkdir(parents=True)
    for name, data in files.items():
        (target / name).write_bytes(data)
    (target / "SHA256SUMS.txt").write_text(checks, encoding="utf-8")


if __name__ == "__main__":
    publish(Path(sys.argv[1]))
