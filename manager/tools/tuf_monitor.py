"""Independent, read-only monitor of the public Manager TUF channel."""

import argparse
import base64
import json
import os
import re
from datetime import UTC, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

import httpx
from filelock import FileLock, Timeout
from tuf.api.metadata import Metadata
from tuf.ngclient import Updater
from tuf_catalog import DEFAULT_DAYS, publication, sha
from tuf_provider import Provider
from tuf_renew import Public

from revival_manager.catalog import _atomic
from revival_manager.catalog.manifest import HERE, MAX_CATALOG
from revival_manager.catalog.transport import METADATA, Repository

OFFLINE = ("root", "targets")


def inspect_public(bootstrap, fingerprint, previous, lab=False):
    """Use a fresh TUF client each time, compare with last verified revisions."""
    if (
        sha(bootstrap) != fingerprint
        or bootstrap == (HERE / "fixture/1.root.json").read_bytes()
    ):
        raise ValueError("Invalid bootstrap")
    with TemporaryDirectory() as work:
        path = Path(work)
        updater = Updater(
            work,
            METADATA,
            fetcher=Public(Provider(lab=True)) if lab else Repository(None, None),
            bootstrap=bootstrap,
        )
        updater.refresh()
        target = updater.get_targetinfo("catalog.json")
        if (
            not target
            or target.length > MAX_CATALOG
            or not re.fullmatch("[a-f0-9]{64}", target.hashes["sha256"])
        ):
            raise ValueError("Missing or oversized catalog")
        raw = {
            role: (path / f"{role}.json").read_bytes()
            for role in (*OFFLINE, "snapshot", "timestamp")
        }
        roles = {k: Metadata.from_bytes(data).signed for k, data in raw.items()}
        root = roles["root"]
        if not root.consistent_snapshot or root.roles["root"].threshold < 2:
            raise ValueError("Unexpected root policy")
        current = {}
        for role, doc in roles.items():
            digest = sha(raw[role])
            if previous:
                old = previous[role]
                if doc.version < old["version"] or (
                    doc.version == old["version"] and digest != old["sha256"]
                ):
                    raise ValueError("Revision conflict")
            current[role] = {
                "version": doc.version,
                "expires": doc.expires.isoformat(),
                "sha256": digest,
            }
            if role != "timestamp":
                (path / f"{doc.version}.{role}.json").write_bytes(raw[role])
        # Reuse the complete read-only project preflight including catalog revision.
        updater.download_target(
            target, str(path / f"{target.hashes['sha256']}.catalog.json"), METADATA
        )
        publication(path, root, raw["root"])
        return current


def warnings_for(roles, now, lifetime):
    issues = []
    remaining = {
        role: datetime.fromisoformat(item["expires"]) - now
        for role, item in roles.items()
    }
    for role in OFFLINE:
        for days in (7, 30, 60):
            if remaining[role] <= timedelta(days=days):
                issues.append(
                    f"{role} entro {days} giorni. Pianifica il rinnovo offline."
                )
                break
    stamp = remaining["timestamp"]
    if stamp <= timedelta(days=min(3, lifetime / 3)) or remaining[
        "snapshot"
    ] <= timedelta(days=3):
        issues.append("Urgente. Verifica e riavvia il rinnovo online.")
    elif stamp <= timedelta(days=lifetime / 2) or remaining["snapshot"] <= timedelta(
        days=7
    ):
        issues.append("Scadenza vicina. Verifica il rinnovo online.")
    elif stamp <= timedelta(days=lifetime - 2):
        issues.append("Rinnovo assente da 48 ore. Verifica lo scheduler.")
    return issues


OPS = "LoreXaI/revival-tuf-ops"
TITLE = "Revival OS TUF · verifica catalogo"


def send(api, issues):
    """Update a single bot-created incident. Never mention anyone in lab."""
    page = api.get(
        "issues",
        params={"state": "open", "creator": "github-actions[bot]", "per_page": 100},
    )
    page.raise_for_status()
    item = next(
        (
            x
            for x in page.json()
            if x["title"] == TITLE
            and "pull_request" not in x
            and x["user"]["login"] == "github-actions[bot]"
        ),
        None,
    )
    body = "@LoreXaI " + (
        "\n".join(issues) or "Catalogo nuovamente verificato e aggiornato."
    )
    if item is None:
        if issues:
            api.post("issues", json={"title": TITLE, "body": body}).raise_for_status()
        return
    url = f"issues/{int(item['number'])}"
    api.post(f"{url}/comments", json={"body": body}).raise_for_status()
    if not issues:
        api.patch(url, json={"state": "closed"}).raise_for_status()


def managed(api, channel, now):
    """Only update health.json on ops-health. Contents API rejects stale file SHAs."""
    if (
        api.get(f"https://api.github.com/repos/{OPS}")
        .raise_for_status()
        .json()["private"]
        is not True
    ):
        raise ValueError("Private repository required")
    endpoint = "contents/health.json"
    response = api.get(endpoint, params={"ref": "ops-health"})
    upload = {"message": "Record TUF public health", "branch": "ops-health"}
    data = {}
    if response.status_code != 404:
        file = response.raise_for_status().json()
        data = json.loads(base64.b64decode(file["content"]))
        upload["sha"] = file["sha"]
    if not isinstance(data, dict) or set(data) - {"production", "lab"}:
        raise ValueError("Invalid health data")
    lab = channel == "lab"
    if not lab and (
        channel != "production" or os.getenv("TUF_MONITOR_ENABLED") != "true"
    ):
        raise ValueError("Inactive channel")
    root = Path("config/lab.root.json" if lab else "config/1.root.json")
    config = (
        {"sha256": sha(root.read_bytes())}
        if lab
        else json.loads(Path("config/monitor.json").read_bytes())
    )
    days = config.get("timestamp_days", DEFAULT_DAYS["timestamp"])
    if type(days) is not int or not 1 <= days <= DEFAULT_DAYS["timestamp"]:
        raise ValueError("Invalid configured lifetime")
    with TemporaryDirectory() as work:
        state = Path(work) / "health.json"
        if channel in data:
            state.write_text(json.dumps(data[channel]))
        args = SimpleNamespace(
            state=state,
            root=root,
            sha256=config["sha256"],
            timestamp_days=days,
            lab=lab,
            notify=None if lab else api,
        )
        result = check(args, now)
        data[channel] = json.loads(state.read_bytes())
    upload["content"] = base64.b64encode(json.dumps(data, indent=2).encode()).decode()
    api.put(endpoint, json=upload).raise_for_status()
    # Production incidents are handled by the private issue, not duplicate run failures.
    return result if lab else 0


def check(args, now):
    state = args.state
    history = json.loads(state.read_bytes()) if state.exists() else {"monitor": 1}
    if not isinstance(history, dict) or history.get("monitor") != 1:
        raise ValueError("Invalid state")
    try:
        roles = inspect_public(
            args.root.read_bytes(), args.sha256, history.get("roles"), args.lab
        )
        issues = warnings_for(roles, now, args.timestamp_days)
        history.update(roles=roles, verified=now.isoformat())
    except Exception:  # noqa: BLE001 - malformed public responses must also alert
        # Never pass HTTP bodies, local paths or untrusted metadata to email or logs.
        issues = [
            "Verifica pubblica fallita. Controlla rete, Root e scadenze prima del recupero."
        ]
    history.update(checked=now.isoformat(), issues=issues)
    sent = history.get("sent", [])
    if args.notify and (
        issues != sent
        or (
            issues
            and now - datetime.fromisoformat(history["notified"]) >= timedelta(days=2)
        )
    ):
        send(args.notify, issues)
        history.update(sent=issues, notified=now.isoformat())
    with _atomic(state) as f:
        f.write(json.dumps(history, indent=2).encode())
    print(
        json.dumps({k: v for k, v in history.items() if k not in ("sent", "notified")})
    )
    return int(bool(issues))


def main(argv):

    parser = argparse.ArgumentParser(prog="tuf_catalog.py monitor")
    if argv == ["--managed"]:
        if (
            os.getenv("GITHUB_REPOSITORY") != OPS
            or os.getenv("GITHUB_REF") != "refs/heads/main"
        ):
            parser.exit(2, "Ambiente amministrativo richiesto.\n")
        try:
            with httpx.Client(
                base_url=f"https://api.github.com/repos/{OPS}/",
                headers={"Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]},
                timeout=30,
                trust_env=False,
            ) as api:
                result = managed(api, os.environ["TUF_CHANNEL"], datetime.now(UTC))
        except (ValueError, KeyError, TypeError, OSError, httpx.HTTPError):
            parser.exit(
                2, "Controlla configurazione, stato, permessi e issue private.\n"
            )
        if result:
            raise SystemExit(result)
        return
    parser.add_argument("--lab", action="store_true")
    parser.set_defaults(notify=None)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument(
        "--timestamp-days",
        type=int,
        choices=range(1, DEFAULT_DAYS["timestamp"] + 1),
        default=DEFAULT_DAYS["timestamp"],
    )
    args = parser.parse_args(argv)
    try:
        if args.state.is_symlink() or args.root.resolve() == args.state.resolve():
            raise ValueError("Invalid state path")
        with FileLock(str(args.state) + ".lock", timeout=5):
            result = check(args, datetime.now(UTC))
    except (
        Timeout,
        OSError,
        ValueError,
        KeyError,
        TypeError,
    ):
        parser.exit(2, "Controlla lo stato locale.\n")
    if result:
        raise SystemExit(result)
