"""Private Actions adapter. Only public metadata and counters survive the runner."""

import json
import os
import subprocess
import sys
import tempfile
import time
from base64 import b64decode, b64encode
from pathlib import Path

import httpx
import tuf_catalog as t
import tuf_renew as renew
from tuf_provider import STAMP, Provider

OPS = "LoreXaI/revival-tuf-ops"


def manual_reservation(digest):
    """Claim the same file revision required by the scheduled writer before upload."""
    endpoint = f"repos/{OPS}/contents"
    rows = json.loads(
        subprocess.check_output(["gh", "api", endpoint + "?ref=ops-state"])
    )
    filename = "renewal.json"
    rev = None
    data = {"status": None, "pending": None}
    endpoint += "/" + filename
    if any(row["name"] == filename for row in rows):
        row = json.loads(
            subprocess.check_output(["gh", "api", endpoint + "?ref=ops-state"])
        )
        rev = row["sha"]
        data = json.loads(b64decode(row["content"]))
    claim = {"manual": digest}
    if data["pending"] not in (None, claim):
        raise ValueError("Another publication is pending")

    def commit(value):
        nonlocal rev
        data["pending"] = value
        payload = {
            "branch": "ops-state",
            "message": "Coordinate approved offline publication",
            "content": b64encode(json.dumps(data, sort_keys=True).encode()).decode(),
        }
        if rev:
            payload["sha"] = rev
        result = subprocess.check_output(
            ["gh", "api", "--method", "PUT", endpoint, "--input", "-"],
            input=json.dumps(payload).encode(),
        )
        rev = json.loads(result)["content"]["sha"]

    commit(claim)
    # Deliberately keep the reservation after an interruption. Only the same
    # authorized timestamp can resume until the owner reconciles the incident.
    return lambda: commit(None)


class Ledger:
    """Compare-and-swap a small public-only checkpoint before external changes."""

    def __init__(self, lab):
        self.url = f"https://api.github.com/repos/{OPS}/contents/{'lab' if lab else 'renewal'}.json"
        self.headers = {
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
            "Cache-Control": "no-cache",
        }
        self.rev = None
        self.last = None
        self.pending = None
        with httpx.Client(timeout=30, trust_env=False) as client:
            response = client.get(
                self.url, params={"ref": "ops-state"}, headers=self.headers
            )
            if response.status_code != 404:
                response.raise_for_status()
                row = response.json()
                self.rev = row["sha"]
                data = json.loads(b64decode(row["content"]))
                self.last = data["status"]
                self.pending = data["pending"]

    def save(self, pending):
        content = json.dumps(
            {"status": self.last, "pending": pending}, sort_keys=True
        ).encode()
        body = {
            "message": "Store verified public TUF checkpoint",
            "branch": "ops-state",
            "content": b64encode(content).decode(),
        }
        if self.rev:
            body["sha"] = self.rev
        with httpx.Client(timeout=30, trust_env=False) as client:
            response = client.put(self.url, json=body, headers=self.headers)
            response.raise_for_status()
            self.rev = response.json()["content"]["sha"]
        self.pending = pending


class Prior:
    def __init__(self, remote, prior):
        self.remote = remote
        self.prior = prior

    def read(self, name):
        return self.prior if name == STAMP else self.remote.public(name)

    public = read


def restore(state, ledger, remote, raw, root):
    if ledger.last:
        t.write(state / "status.json", json.dumps(ledger.last).encode())
    if ledger.pending is None:
        return
    if "manual" in ledger.pending:
        raise ValueError("Owner publication in progress")
    work = state / "pending"
    work.mkdir()
    prior = Prior(remote, ledger.pending["prior"].encode())
    renew.source(prior, raw, root, work / "source")
    _, _, catalog = t.validated_targets(work / "source", root)
    renew.sync(prior, work / "cache", raw, prior.prior, catalog)
    candidate = work / "next"
    candidate.mkdir()
    for path in (work / "source").iterdir():
        if path.name.endswith((".root.json", ".targets.json", ".catalog.json")):
            t.write(candidate / path.name, path.read_bytes())
    stamp = ledger.pending["timestamp"].encode()
    number = t.verified(stamp, root, "timestamp").version
    t.write(candidate / STAMP, stamp)
    t.write(candidate / f"{number}.snapshot.json", ledger.pending["snapshot"].encode())
    t.publication(candidate, root, raw)


def cycle(lab, work):
    ledger = Ledger(lab)
    if lab:
        # Public reads only. Never load a provider credential in a rehearsal.
        remote = Provider(lab=True)
        raw = Path("config/lab.root.json").read_bytes()
        root = t.validate_root(raw, t.sha(raw))
        if raw != remote.public("1.root.json"):
            raise ValueError("Unexpected lab")
        renew.source(remote, raw, root, work / "public")
        _, _, catalog = t.validated_targets(work / "public", root)
        stamp = (work / "public" / STAMP).read_bytes()
        renew.sync(remote, work / "cache", raw, stamp, catalog)
        version = t.verified(stamp, root, "timestamp").version
        if ledger.last and version < ledger.last["version"]:
            raise ValueError("Lab rollback")
        ledger.last = {"version": version, "timestamp_sha256": t.sha(stamp)}
        ledger.save(None)
        if Ledger(True).last != ledger.last:
            raise ValueError("Lab checkpoint unavailable")
        return ledger.last

    policy = json.loads(Path("config/policy.json").read_bytes())
    raw = Path("config/root.json").read_bytes()
    path = Path("config/previous.root.json")
    previous = path.read_bytes() if path.exists() else None
    root = t.validate_root(raw, policy["root_sha256"], previous)
    if raw == Path("config/lab.root.json").read_bytes():
        raise ValueError("Lab root in production")
    creds = work / "creds"
    creds.mkdir(mode=0o700)
    for name in (
        "snapshot.pem",
        "snapshot.pass",
        "timestamp.pem",
        "timestamp.pass",
        "publisher",
    ):
        value = os.environ[name.upper().replace(".", "_")].encode()
        if not value:
            raise ValueError("Missing environment credential")
        t.write(creds / name, value)
    remote = Provider(creds / "publisher")
    renew.policy_check(policy, remote.repo)
    restore(work, ledger, remote, raw, root)
    result = renew.run(remote, work, policy, raw, creds, previous, save=ledger.save)
    if ledger.pending or ledger.last != result:
        ledger.last = result
        ledger.save(None)
    return result


def main():
    if (
        os.environ.get("GITHUB_REPOSITORY") != OPS
        or os.environ.get("GITHUB_REF") != "refs/heads/main"
        or os.environ.get("GITHUB_EVENT_NAME") not in {"schedule", "workflow_dispatch"}
        or sys.argv[1:] not in (["lab"], ["production"])
    ):
        return 2
    for wait in (0, 30, 90):
        time.sleep(wait)
        try:
            with tempfile.TemporaryDirectory() as work:
                result = cycle(sys.argv[1] == "lab", Path(work))
            print(json.dumps(result))
            return 0
        except Exception as error:  # noqa: BLE001 - prevent disclosure of provider responses
            print(
                f"Rinnovo sospeso ({type(error).__name__}). Verificare lo stato prima della ripresa.",
                flush=True,
            )
    return 1


if __name__ == "__main__":
    sys.exit(main())
