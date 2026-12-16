"""Read-only preflight for a proposed v1 firmware publication."""

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

from revival_manager.catalog.manifest import CatalogError, parse_catalog


def check(raw: bytes, release_id: str, assets: Path, repository: Path, *, kind="firmware"):
    catalog = parse_catalog(raw)
    release = next((r for r in catalog["releases"] if r["release_id"] == release_id), None)
    if not release or release["kind"] != kind or release["withdrawn"]:
        raise CatalogError("missing-firmware")
    if any(q["scope"] == "fixture" for q in release["qualification"]):
        raise CatalogError("synthetic-release")
    git = ["git", "-C", str(repository)]
    commit = subprocess.check_output(
        [*git, "rev-parse", "--verify", "refs/tags/" + release_id + "^{commit}"],
        text=True,
    ).strip()
    if commit != release["source_commit"]:
        raise CatalogError("tag-mismatch")
    for artifact in release["artifacts"]:
        path = assets / artifact["name"]
        if path.is_symlink() or not path.is_file() or path.stat().st_size != artifact["size"]:
            raise CatalogError("invalid-file")
        digest = hashlib.sha256()
        with path.open("rb") as stream:
            while chunk := stream.read(1024 * 1024):
                digest.update(chunk)
        if digest.hexdigest() != artifact["sha256"]:
            raise CatalogError("asset-mismatch")
        if artifact["id"] == release["source_archive"]:
            archive = hashlib.sha256()
            with subprocess.Popen([*git, "archive", "--format=tar", commit],
                                  stdout=subprocess.PIPE) as process:
                while chunk := process.stdout.read(1024 * 1024):
                    archive.update(chunk)
                if process.wait() or archive.digest() != digest.digest():
                    raise CatalogError("source-mismatch")
    return {"release_id": release_id, "commit": commit, "assets": len(release["artifacts"]),
            "target": "catalog.json", "length": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("catalog", type=Path)
    parser.add_argument("release_id")
    parser.add_argument("assets", type=Path)
    parser.add_argument("--repository", type=Path, default=Path.cwd())
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.catalog.read_bytes(), args.release_id, args.assets, args.repository)))
    except (CatalogError, OSError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
