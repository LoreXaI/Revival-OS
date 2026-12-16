"""One fixed online operation. Offline signing and enrollment are never dispatched here."""

import argparse
import json
import os
import tempfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import tuf_catalog as t
from filelock import FileLock
from tuf.api.exceptions import DownloadHTTPError
from tuf.ngclient import Updater
from tuf.ngclient.fetcher import FetcherInterface
from tuf_provider import STAMP, Provider

from revival_manager.catalog import _atomic
from revival_manager.catalog.transport import METADATA


class Public(FetcherInterface):
    def __init__(self, remote):
        self.remote = remote

    def _fetch(self, url):
        if not url.startswith(METADATA):
            raise ValueError("Unexpected client location")
        data = self.remote.public(url[len(METADATA) :])
        if data is None:
            raise DownloadHTTPError("Missing metadata", 404)
        yield data


def sync(remote, cache, raw, expected, catalog):
    client = Updater(str(cache), METADATA, fetcher=Public(remote), bootstrap=raw)
    client.refresh()
    target = client.get_targetinfo("catalog.json")
    if not target or target.hashes.get("sha256") != t.sha(catalog):
        raise ValueError("Unexpected catalog")
    if (cache / STAMP).read_bytes() != expected:
        raise ValueError("Unexpected timestamp")
    client.download_target(target, str(cache / "catalog.json"), METADATA)
    if (cache / "catalog.json").read_bytes() != catalog:
        raise ValueError("Public catalog differs")


def online_key(credentials, role, root):
    if role not in ("snapshot", "timestamp"):
        raise ValueError("Offline role")
    sealed = (credentials / (role + ".pem")).read_bytes()
    secret = (credentials / (role + ".pass")).read_bytes()
    if not sealed.startswith(b"-----BEGIN ENCRYPTED PRIVATE KEY-----") or not secret:
        raise ValueError("Encrypted online key required")
    key = t.pem.load_pem_private_key(sealed, secret)
    signer = t.CryptoSigner(key)
    if (
        not isinstance(key, t.Ed25519PrivateKey)
        or signer.public_key.keyid not in root.roles[role].keyids
    ):
        raise ValueError("Unexpected signing role")
    return signer


def finalize_approved(args, root, raw):
    """Use only the two online credentials after an explicit signed handoff."""
    credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
    targets, proof, catalog = t.validated_targets(args.directory, root)
    if t.sha(proof) != args.approved_targets:
        raise ValueError("Unexpected offline handoff")
    with tempfile.TemporaryDirectory() as work:
        source = Path(work)
        t.write(source / f"{targets.version}.targets.json", proof)
        t.write(source / f"{t.sha(catalog)}.catalog.json", catalog)
        t.finalize(
            source,
            root,
            raw,
            args.version,
            online_key(credentials, "snapshot", root),
            online_key(credentials, "timestamp", root),
            args.output,
            snapshot_days=args.snapshot_days,
            timestamp_days=args.timestamp_days,
        )
    return t.publication(args.output, root, raw)


def policy_check(policy, repo):
    if (
        set(policy)
        != {
            "repository",
            "root_sha256",
            "initial_timestamp_sha256",
            "snapshot_days",
            "timestamp_days",
            "enabled",
        }
        or any(type(policy[k]) is not int for k in ("snapshot_days", "timestamp_days"))
        or policy["snapshot_days"] < 8
        or policy["enabled"] is not True
        or policy["repository"] != repo
        or not all(
            t.re.fullmatch("[0-9a-f]{64}", policy[k])
            for k in ("root_sha256", "initial_timestamp_sha256")
        )
    ):
        raise ValueError("Unapproved renewal environment")
    if (
        not timedelta(days=3)
        <= t.lifetime("timestamp", policy["timestamp_days"])
        < t.lifetime("snapshot", policy["snapshot_days"])
    ):
        raise ValueError("Invalid renewal margins")


def source(remote, raw, root, folder):
    stamp = remote.read(STAMP)
    version = t.verified(stamp, root, "timestamp").version
    snap = remote.read(f"{version}.snapshot.json")
    snapshot = t.verified(snap, root, "snapshot")
    if set(snapshot.meta) != {"targets.json"}:
        raise ValueError("Unexpected snapshot")
    number = snapshot.meta["targets.json"].version
    proof = remote.read(f"{number}.targets.json")
    targets = t.verified(proof, root, "targets")
    digest = targets.targets["catalog.json"].hashes["sha256"]
    folder.mkdir()
    for name, value in [
        (STAMP, stamp),
        (f"{version}.snapshot.json", snap),
        (f"{number}.targets.json", proof),
        (f"{root.version}.root.json", raw),
        (f"{digest}.catalog.json", remote.read(f"{digest}.catalog.json")),
    ]:
        t.write(folder / name, value)
    t.publication(folder, root, raw)


def run(remote, state, policy, raw, credentials, previous=None, *, save=None):
    policy_check(policy, remote.repo)
    root = t.validate_root(raw, policy["root_sha256"], previous)
    if (
        len(root.roles["root"].keyids) != 3
        or root.roles["root"].threshold != 2
        or any(
            len(root.roles[r].keyids) != 1 or root.roles[r].threshold != 1
            for r in ("targets", "snapshot", "timestamp")
        )
    ):
        raise ValueError("Unexpected authority")
    with (
        FileLock(state / "publication.lock", timeout=0),
        tempfile.TemporaryDirectory(dir=state) as d,
    ):
        if remote.read(f"{root.version}.root.json") != raw:
            raise ValueError("Public root mismatch")
        health = state / "status.json"
        last = json.loads(health.read_bytes()) if health.exists() else None
        pending = state / "pending"
        if (
            last
            and pending.exists()
            and t.sha((pending / "next" / STAMP).read_bytes())
            == last["timestamp_sha256"]
            and remote.read(STAMP) == (pending / "next" / STAMP).read_bytes()
        ):
            # A crash after the status commit left a completed transaction.
            pending.rename(Path(d) / "completed")
        work = pending if pending.exists() else Path(d)
        old = work / "source"
        if not pending.exists():
            source(remote, raw, root, old)
        t.publication(old, root, raw)
        targets, proof, catalog = t.validated_targets(old, root)
        previous_stamp = (old / STAMP).read_bytes()
        stamp = t.verified(previous_stamp, root, "timestamp")
        if last:
            if (
                stamp.version < last["version"]
                or (
                    stamp.version == last["version"]
                    and t.sha(previous_stamp) != last["timestamp_sha256"]
                )
                or targets.version < last["targets"]
                or (
                    targets.version == last["targets"]
                    and t.sha(proof) != last["targets_sha256"]
                )
            ):
                raise ValueError("Rollback or equivocation")
        elif t.sha(previous_stamp) != policy["initial_timestamp_sha256"]:
            raise ValueError("First run needs approved timestamp")
        now = datetime.now(UTC)
        remote.check_heads(root.version, targets.version)
        parsed = t.parse_catalog(catalog)
        remote.verify_assets(parsed)
        if not pending.exists():
            if max(remote.versions()) != stamp.version:
                raise ValueError("Incomplete publication")
            sync(remote, work / "cache", raw, previous_stamp, catalog)
            if (
                last
                and stamp.version == last["version"]
                and now < datetime.fromisoformat(last["next_check"])
            ):
                return last
            t.finalize(
                old,
                root,
                raw,
                stamp.version + 1,
                online_key(credentials, "snapshot", root),
                online_key(credentials, "timestamp", root),
                work / "next",
                snapshot_days=policy["snapshot_days"],
                timestamp_days=policy["timestamp_days"],
            )
            t.publication(work / "next", root, raw)
            work.rename(pending)
        candidate = pending / "next"
        t.publication(candidate, root, raw)
        _, new_proof, new_catalog = t.validated_targets(candidate, root)
        new_stamp = (candidate / STAMP).read_bytes()
        version = stamp.version + 1
        name = f"{version}.snapshot.json"
        snapshot = (candidate / name).read_bytes()
        if (new_proof, new_catalog) != (proof, catalog) or t.verified(
            new_stamp, root, "timestamp"
        ).version != version:
            raise ValueError("Unauthorized content")
        for filename, expected in [
            (f"{targets.version}.targets.json", proof),
            (f"{t.sha(catalog)}.catalog.json", catalog),
        ]:
            if remote.read(filename) != expected:
                raise ValueError("Public offline content changed")
        if save:
            save({"prior":previous_stamp.decode(),"snapshot":snapshot.decode(),"timestamp":new_stamp.decode()})
        remote.publish(name, snapshot, new_stamp, previous_stamp)
        with tempfile.TemporaryDirectory(dir=state) as fresh:
            sync(remote, Path(fresh), raw, new_stamp, catalog)
        sync(remote, pending / "cache", raw, new_stamp, catalog)
        remote.verify_assets(parsed)
        result = {
            "version": version,
            "targets": targets.version,
            "targets_sha256": t.sha(proof),
            "timestamp_sha256": t.sha(new_stamp),
            "snapshot_sha256": t.sha(snapshot),
            "catalog_sha256": t.sha(catalog),
            "verified_at": now.isoformat(),
            "next_check": (now + timedelta(hours=23)).isoformat(),
            "sync": ["fresh", "cached"],
            "expires": {
                role: doc.expires.isoformat()
                for role, doc in (
                    ("root", root),
                    ("targets", targets),
                    ("snapshot", t.verified(snapshot, root, "snapshot")),
                    ("timestamp", t.verified(new_stamp, root, "timestamp")),
                )
            },
        }
        with _atomic(health) as stream:
            stream.write(json.dumps(result, sort_keys=True).encode())
        with tempfile.TemporaryDirectory(dir=state) as cleanup:
            pending.rename(Path(cleanup) / "completed")
        return result


def main(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("policy", "state", "root", "previous"):
        parser.add_argument("--" + arg, type=Path, required=arg != "previous")
    parser.add_argument("--lab", action="store_true")
    args = parser.parse_args(argv)
    try:
        credentials = Path(os.environ["CREDENTIALS_DIRECTORY"])
        policy = json.loads(args.policy.read_bytes())
        remote = Provider(None if args.lab else credentials / "publisher", lab=args.lab)
        print(
            json.dumps(
                run(
                    remote,
                    args.state,
                    policy,
                    args.root.read_bytes(),
                    credentials,
                    args.previous.read_bytes() if args.previous else None,
                )
            )
        )
    except Exception as error:  # noqa: BLE001 - never expose credentials in job logs
        print(
            f"Rinnovo sospeso ({type(error).__name__}). Verificare stato e metadati remoti. Conservare lo staging e ripetere lo stesso comando."
        )
        return 1
