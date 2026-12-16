"""Owner-operated TUF ceremony. No key material belongs in the application."""

import argparse
import getpass
import hashlib
import json
import os
import re
import subprocess
import warnings
from datetime import UTC, datetime, timedelta
from pathlib import Path

from check_release import check
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)
from securesystemslib.signer import CryptoSigner, SSlibKey
from tuf.api.exceptions import RepositoryError
from tuf.api.metadata import (
    Metadata,
    MetaFile,
    Root,
    Snapshot,
    TargetFile,
    Targets,
    Timestamp,
)

from revival_manager.catalog import CatalogError
from revival_manager.catalog.distribution import distribution
from revival_manager.catalog.manifest import HERE, parse_catalog
from revival_manager.catalog.public import _pages, _release

REPO = "LoreXaI/Revival-OS"
TAG = "manager-catalog-v1"
ROLES = ("root-1", "root-2", "root-3", "targets", "snapshot", "timestamp")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write(path: Path, data: bytes):
    """Exclusive creation. The tool never replaces an existing key or artifact."""
    with os.fdopen(
        os.open(
            path,
            os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0),
            0o600,
        ),
        "wb",
    ) as stream:
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())


def password(prompt):
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        return getpass.getpass(prompt).encode()


def signer(path):
    raw = path.read_bytes()
    if not raw.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----"):
        raise ValueError("Expected encrypted PKCS#8")
    key = pem.load_pem_private_key(raw, password(f"Passphrase {path.name}: "))
    if not isinstance(key, Ed25519PrivateKey):
        raise TypeError("Expected Ed25519")
    return CryptoSigner(key)


def public(path):
    key = pem.load_pem_public_key(path.read_bytes())
    if not isinstance(key, Ed25519PublicKey):
        raise TypeError("Expected Ed25519")
    return SSlibKey.from_crypto(key)


def _copy_key(path, sealed, secret, public_key):
    write(path, sealed)
    readback = path.read_bytes()
    if readback != sealed:
        raise ValueError("Encrypted key readback failed")
    key = pem.load_pem_private_key(readback, secret)
    if (
        not isinstance(key, Ed25519PrivateKey)
        or key.public_key().public_bytes(
            pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo
        )
        != public_key
    ):
        raise ValueError("Public key readback failed")


def keygen(role, owner, backup, second_backup=None):
    """One role per invocation. All output directories must exist and differ."""
    directories = [owner, backup]
    if second_backup is not None:
        directories.append(second_backup)
    if role not in ROLES or not all(path.is_dir() for path in directories):
        raise ValueError("Existing directories required")
    if any(
        d.samefile(other)
        for i, d in enumerate(directories)
        for other in directories[:i]
    ):
        raise ValueError("Separate key and backup locations required")
    destinations = [d / f"{role}.pem" for d in directories]
    public_path = owner / f"{role}.pub"
    if any(p.exists() or p.is_symlink() for p in [*destinations, public_path]):
        raise ValueError("Use fresh locations for each rotation")
    if input(f"Generare la chiave {role}? Digita {role} per confermare: ") != role:
        raise ValueError("Cancelled")
    secret = password("Nuova passphrase dedicata: ")
    if len(secret) < 16 or secret != password("Ripeti passphrase: "):
        raise ValueError("Use at least 16 bytes and repeat exactly")
    private = Ed25519PrivateKey.generate()
    sealed = private.private_bytes(
        pem.Encoding.PEM, pem.PrivateFormat.PKCS8, pem.BestAvailableEncryption(secret)
    )
    pub = private.public_key().public_bytes(
        pem.Encoding.PEM, pem.PublicFormat.SubjectPublicKeyInfo
    )
    write(public_path, pub)
    if public_path.read_bytes() != pub:
        raise ValueError("Public key readback failed")
    for path in destinations:
        _copy_key(path, sealed, secret, pub)
    return public(public_path).keyid


def recover(backup, trusted_public, destination):
    # Read once so the bytes checked are exactly the bytes restored.
    sealed = backup.read_bytes()
    secret = password("Passphrase backup: ")
    key = pem.load_pem_private_key(sealed, secret)
    if CryptoSigner(key).public_key.keyid != public(trusted_public).keyid:
        raise ValueError("Wrong backup")
    _copy_key(destination, sealed, secret, trusted_public.read_bytes())


def new_root(keys, version):
    root = Root(version=version, expires=datetime.now(UTC) + timedelta(days=365))
    for role in ROLES:
        key = public(keys / (role + ".pub"))
        if key.keyid in root.keys:
            raise ValueError("Every role requires an independent key")
        root.add_key(key, role.split("-")[0])
    root.roles["root"].threshold = 2
    return Metadata(root).to_bytes()


def sign_root(candidate, key):
    metadata = Metadata.from_bytes(candidate)
    if metadata.signed.type != "root":
        raise ValueError("Expected root")
    metadata.sign(signer(key), append=True)
    return metadata.to_bytes()


def verified(raw, root, role, *, allow_expired=False):
    doc = Metadata.from_bytes(raw)
    if doc.signed.type != role or (not allow_expired and doc.signed.is_expired()):
        raise ValueError("Unexpected or expired role")
    root.verify_delegate(role, doc.signed_bytes, doc.signatures)
    return doc.signed


def validate_root(raw, fingerprint, previous=None):
    if sha(raw) != fingerprint or raw == (HERE / "fixture/1.root.json").read_bytes():
        raise ValueError("Unapproved root")
    root = verified(raw, Metadata.from_bytes(raw).signed, "root")
    ids = [kid for role in root.roles.values() for kid in role.keyids]
    if (
        not root.consistent_snapshot
        or root.roles["root"].threshold < 2
        or len(ids) != len(set(ids))
        or set(ids) != root.keys.keys()
    ):
        raise ValueError("Invalid root policy")
    if root.version > 1:
        if not previous:
            raise ValueError("Previous approved root required")
        old = verified(
            previous, Metadata.from_bytes(previous).signed, "root", allow_expired=True
        )
        if old.version + 1 != root.version:
            raise ValueError("Skipped root version")
        verified(raw, old, "root")
    return root


def signed(role, key, root):
    metadata = Metadata(role)
    metadata.sign(signer(key))
    raw = metadata.to_bytes()
    verified(raw, root, role.type)
    return raw


def stage_targets(root, catalog, assets, repository, key, output):
    """Run on the offline targets host against the reviewed checkout and release mirror."""
    raw = catalog.read_bytes()
    parsed = parse_catalog(raw)
    for release in parsed["releases"]:
        if release["withdrawn"]:
            continue
        tag = release["release_id"]
        if (
            tag == TAG
            or tag.startswith("manager-") != (release["kind"] == "manager")
            or not distribution(release)
        ):
            raise ValueError("Release incompatible with public export policy")
        check(raw, tag, assets / tag, repository, kind=release["kind"])
    target = TargetFile.from_data("catalog.json", raw, ["sha256"])
    role = Targets(
        version=parsed["metadata_version"],
        expires=datetime.now(UTC) + timedelta(days=90),
        targets={target.path: target},
    )
    proof = signed(role, key, root)
    output.mkdir()
    write(output / f"{role.version}.targets.json", proof)
    write(output / f"{sha(raw)}.catalog.json", raw)


def validated_targets(directory, root):
    (targets_path,) = directory.glob("*.targets.json")
    raw = targets_path.read_bytes()
    targets = verified(raw, root, "targets")
    if targets_path.name != f"{targets.version}.targets.json" or set(
        targets.targets
    ) != {"catalog.json"}:
        raise ValueError("Unexpected target set")
    target = targets.targets["catalog.json"]
    digest = target.hashes["sha256"]
    if not re.fullmatch("[a-f0-9]{64}", digest):
        raise ValueError("Invalid target digest")
    catalog = (directory / f"{digest}.catalog.json").read_bytes()
    target.verify_length_and_hashes(catalog)
    if parse_catalog(catalog)["metadata_version"] != targets.version:
        raise ValueError("Catalog revision mismatch")
    return targets, raw, catalog


def finalize(directory, root, root_bytes, version, snapshot_key, timestamp_key, output):
    targets, raw, catalog = validated_targets(directory, root)
    now = datetime.now(UTC)
    snapshot = Snapshot(
        version=version,
        expires=now + timedelta(days=14),
        meta={"targets.json": MetaFile.from_data(targets.version, raw, ["sha256"])},
    )
    snap = signed(snapshot, snapshot_key, root)
    stamp = Timestamp(
        version=version,
        expires=now + timedelta(days=3),
        snapshot_meta=MetaFile.from_data(version, snap, ["sha256"]),
    )
    timestamp = signed(stamp, timestamp_key, root)
    output.mkdir()
    for name, data in [
        (f"{root.version}.root.json", root_bytes),
        (f"{sha(catalog)}.catalog.json", catalog),
        (f"{targets.version}.targets.json", raw),
        (f"{version}.snapshot.json", snap),
        ("timestamp.json", timestamp),
    ]:
        write(output / name, data)


def publication(directory, root, root_bytes, approve=None):
    """Validate all five public files. Only an explicit timestamp digest permits upload."""
    targets, raw, catalog = validated_targets(directory, root)
    stamp = (directory / "timestamp.json").read_bytes()
    timestamp = verified(stamp, root, "timestamp")
    version = timestamp.version
    snap = (directory / f"{version}.snapshot.json").read_bytes()
    snapshot = verified(snap, root, "snapshot")
    timestamp.snapshot_meta.verify_length_and_hashes(snap)
    snapshot.meta["targets.json"].verify_length_and_hashes(raw)
    if (
        timestamp.snapshot_meta.version != version
        or snapshot.version != version
        or snapshot.meta["targets.json"].version != targets.version
    ):
        raise ValueError("Mixed versions")
    files = {
        f"{root.version}.root.json": root_bytes,
        f"{sha(catalog)}.catalog.json": catalog,
        f"{targets.version}.targets.json": raw,
        f"{version}.snapshot.json": snap,
        "timestamp.json": stamp,
    }
    for name, data in files.items():
        path = directory / name
        if path.is_symlink() or path.read_bytes() != data:
            raise ValueError("Unexpected publication file")
    plan = {name: sha(data) for name, data in files.items()}
    if approve is None:
        return plan
    if approve != plan["timestamp.json"]:
        raise ValueError("Review timestamp digest first")
    # Confirm the complete tags and assets as an anonymous desktop client
    # sees them before changing the metadata release.
    tags = {row["name"]: row["commit"]["sha"] for row in _pages("tags")}
    rows = {row["tag_name"]: row for row in _pages("releases") if not row["draft"]}
    for release in parse_catalog(catalog)["releases"]:
        tag = release["release_id"]
        if not release["withdrawn"] and (
            tag not in rows
            or _release(rows[tag], tags.get(tag, ""), release, legacy=False)["trust"]
            != "tuf"
        ):
            raise ValueError("Published release mismatch")
    remote = json.loads(
        subprocess.check_output(["gh", "api", f"repos/{REPO}/releases/tags/{TAG}"])
    )
    if remote["tag_name"] != TAG or remote["draft"]:
        raise ValueError("Expected existing public metadata release")
    current = {item["name"]: item.get("digest") for item in remote["assets"]}
    for name, digest in plan.items():
        if (
            name != "timestamp.json"
            and name in current
            and current[name] != f"sha256:{digest}"
        ):
            raise ValueError("Remote immutable asset differs")
    prior = [
        int(m[1])
        for name in current
        if (m := re.fullmatch(r"(\d+)\.snapshot\.json", name))
    ]
    if prior and version < max(prior):
        raise ValueError("Older snapshot")
    for role, number in (("root", root.version), ("targets", targets.version)):
        for name in current:
            match = re.fullmatch(rf"(\d+)\.{role}\.json", name)
            if match and number < int(match[1]):
                raise ValueError("Obsolete metadata")

    for name, digest in plan.items():
        if current.get(name) == f"sha256:{digest}":
            continue
        path = directory / name
        if path.is_symlink() or sha(path.read_bytes()) != digest:
            raise ValueError("Asset changed")
        cmd = ["gh", "release", "upload", TAG, str(path.absolute()), "--repo", REPO]
        if name == "timestamp.json" and name in current:
            cmd.append("--clobber")
        subprocess.run(cmd, check=True)
    return plan


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    for name, args in {
        "keygen": "role owner backup",
        "recover": "backup trusted_public destination",
        "new-root": "keys version output",
        "sign-root": "candidate key output",
        "bootstrap": "output",
        "targets": "catalog assets repository key output",
        "finalize": "directory version snapshot_key timestamp_key output",
        "publish": "directory",
    }.items():
        sub = commands.add_parser(name)
        if name in {"bootstrap", "targets", "finalize", "publish"}:
            sub.add_argument("--root", type=Path, required=True)
            sub.add_argument(
                "--sha256", required=True, help="independently reviewed root digest"
            )
            sub.add_argument("--previous", type=Path)
        for arg in args.split():
            if arg == "role":
                sub.add_argument(arg, choices=ROLES)
            else:
                sub.add_argument(arg, type=int if arg == "version" else Path)
        if name == "keygen":
            sub.add_argument("--second-backup", type=Path)
        if name == "publish":
            sub.add_argument(
                "--approve",
                help="Upload only after reviewing this exact timestamp digest",
            )
    a = parser.parse_args()
    if hasattr(a, "root"):
        raw = a.root.read_bytes()
        root = validate_root(
            raw, a.sha256, a.previous.read_bytes() if a.previous else None
        )
    if getattr(a, "version", 1) < 1:
        parser.error("Use positive versions")
    if a.action == "keygen":
        print(keygen(a.role, a.owner, a.backup, a.second_backup))
    elif a.action == "recover":
        recover(a.backup, a.trusted_public, a.destination)
    elif a.action == "new-root":
        write(a.output, new_root(a.keys, a.version))
    elif a.action == "sign-root":
        candidate = a.candidate.read_bytes()
        if input("Type reviewed candidate SHA-256 to authorize signature: ") != sha(
            candidate
        ):
            raise ValueError("Digest mismatch")
        result = sign_root(candidate, a.key)
        write(a.output, result)
        print(sha(result))
    elif a.action == "bootstrap":
        write(a.output, f"PROJECT_ROOT = {raw!r}\n".encode())
    elif a.action == "targets":
        stage_targets(root, a.catalog, a.assets, a.repository, a.key, a.output)
    elif a.action == "finalize":
        finalize(
            a.directory, root, raw, a.version, a.snapshot_key, a.timestamp_key, a.output
        )
    elif a.action == "publish":
        print(json.dumps(publication(a.directory, root, raw, a.approve), indent=2))


if __name__ == "__main__":
    try:
        main()
    except (
        ValueError,
        TypeError,
        KeyError,
        OSError,
        EOFError,
        RepositoryError,
        CatalogError,
        subprocess.CalledProcessError,
        getpass.GetPassWarning,
    ) as error:
        # Keep key paths, exception context and private inputs out of automation logs.
        raise SystemExit(
            f"Operazione interrotta ({type(error).__name__}). Verifica input e copie prima di riprovare."
        ) from None
