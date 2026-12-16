"""Generate disposable TUF metadata for the inert Manager demonstration only."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from securesystemslib.signer import CryptoSigner
from tuf.api.metadata import MetaFile, Metadata, Root, Snapshot, TargetFile, Targets, Timestamp

FIXTURE = Path(__file__).resolve().parents[1] / "src/revival_manager/catalog/fixture"


def generate(destination: Path, *, expires=datetime(2036, 1, 1, tzinfo=timezone.utc)):
    destination.mkdir(parents=True, exist_ok=True)
    payload = b"Revival OS Manager synthetic source placeholder. No executable content.\n"
    asset = {
        "id": "source", "role": "source", "name": "demo-source.txt", "type": "text",
        "sha256": hashlib.sha256(payload).hexdigest(), "size": len(payload),
        "dependencies": [], "release_id": "fixture-preview-1", "source_commit": "0" * 40,
    }
    release = {
        "release_id": asset["release_id"], "kind": "firmware", "version": "0.0.0rc1",
        "channel": "preview", "source_commit": asset["source_commit"], "source_archive": "source",
        "supported_profiles": [{"model": "TS-419P+", "profile": "ts419pplus", "architecture": "armv5"}],
        "manager_contract": {"min": 1, "max": 1}, "supported_operations": ["build"],
        "artifacts": [asset], "workspace_bytes": len(payload),
        "build_environment": {"recipe": "demo", "runtime": "none", "dependencies": [], "compile": False},
        "compatibility": {op + "_from": [] for op in ("install", "update", "rollback", "recovery", "package")},
        "qualification": [{"operation": "build", "scope": "fixture", "evidence": "test_catalog.py",
                           "limits": "Dry run only", "requires": ["source"]}],
        "packages": [], "notes": "Synthetic fixture · Simulazione · No firmware",
        "published_at": "2026-01-01T00:00:00Z", "withdrawn": False,
    }
    raw = json.dumps({"schema_version": 1, "metadata_version": 1, "releases": [release]},
                     indent=2).encode()
    target = TargetFile.from_data("catalog.json", raw, ["sha256"])
    (destination / (target.hashes["sha256"] + ".catalog.json")).write_bytes(raw)
    (destination / asset["name"]).write_bytes(payload)
    root = Root(expires=expires, consistent_snapshot=True)
    signers = {role: CryptoSigner.generate_ed25519() for role in root.roles}
    for role, signer in signers.items():
        root.add_key(signer.public_key, role)

    def write(role):
        metadata = Metadata(role)
        metadata.sign(signers[role.type])
        data = metadata.to_bytes()
        name = "timestamp.json" if role.type == "timestamp" else f"1.{role.type}.json"
        (destination / name).write_bytes(data)
        return MetaFile.from_data(1, data, ["sha256"])

    write(root)
    targets = write(Targets(expires=expires, targets={target.path: target}))
    snapshot = write(Snapshot(expires=expires, meta={"targets.json": targets}))
    write(Timestamp(expires=expires, snapshot_meta=snapshot))


if __name__ == "__main__":
    generate(FIXTURE)
