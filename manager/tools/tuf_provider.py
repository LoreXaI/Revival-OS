"""GitHub transport for online renewal under the common publisher lock."""

import hashlib
import json
import re
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import httpx
from tuf.api.exceptions import DownloadHTTPError

from revival_manager.catalog.public import _release
from revival_manager.catalog.transport import github

TAG = "manager-catalog-v1"
LAB = "LoreXaI/revival-tuf-lab"
PROJECT = "LoreXaI/Revival-OS"
STAMP = "timestamp.json"


def _digest(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _get(url):
    # Redirects for the only mutable object may outlive its asset ID.
    if url.endswith("/" + STAMP):
        url += f"?check={time.time_ns()}"
    data = bytearray()
    for chunk in github(url):
        if len(data) + len(chunk) > 8 * 1024 * 1024:
            raise ValueError("Oversized metadata")
        data.extend(chunk)
    return bytes(data)


def _numbers(assets, role):
    return {
        int(m[1])
        for name in assets
        if (m := re.fullmatch(rf"([1-9][0-9]*)\.{role}\.json", name))
    }


class Provider:
    """Read anonymously. A production writer requires an explicit credential."""

    def __init__(self, token_file: Path | None = None, *, lab=False):
        if lab and token_file is not None:
            raise ValueError("Separate laboratory credentials required")
        self.repo = LAB if lab else PROJECT
        self.api = f"https://api.github.com/repos/{self.repo}/"
        self._credential = token_file
        self._release_id = None
        self._heads = None
        self._offline = {}

    def read(self, name):
        if not re.fullmatch(
            r"timestamp\.json|[1-9][0-9]*\.(root|targets|snapshot)\.json|[a-f0-9]{64}\.catalog\.json",
            name,
        ):
            raise ValueError("Unexpected metadata name")
        try:
            data = _get(
                f"https://github.com/{self.repo}/releases/download/{TAG}/{name}"
            )
            digest = _digest(data)
            if (
                name.endswith((".root.json", ".targets.json", ".catalog.json"))
                and self._offline.setdefault(name, digest) != digest
            ):
                raise ValueError("Offline metadata changed")
            return data
        except DownloadHTTPError as exc:
            if exc.status_code != 404:
                raise
            return None

    public = read

    def _authorized_client(self):
        if self._credential is None:
            raise ValueError("No publisher credential")
        token = self._credential.read_text("ascii").strip()
        if not re.fullmatch(r"[a-zA-Z0-9_.-]+", token):
            raise ValueError("Invalid publisher credential")
        return httpx.Client(
            timeout=30,
            trust_env=False,
            follow_redirects=False,
            headers={"Authorization": f"Bearer {token}"},
        )

    def _inventory(self, endpoint):
        url = self.api + endpoint
        if self._credential is None:
            return json.loads(
                _get(url + ("&" if "?" in url else "?") + f"check={time.time_ns()}")
            )
        # Paginating long histories repeatedly can exhaust the anonymous limit.
        # Only inventory goes through this fixed, authenticated API endpoint.
        with self._authorized_client() as client:
            response = client.get(url, headers={"Cache-Control": "no-cache"})
            if response.status_code != 200:
                raise ValueError(f"GitHub inventory failed ({response.status_code})")
            return response.json()

    def _pages(self, endpoint):
        for page in range(1, 21):
            path = f"{endpoint}?per_page=100&page={page}"
            rows = (
                self._inventory(path)
                if endpoint.endswith("/assets")
                else json.loads(_get(self.api + path))
            )
            if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
                raise ValueError("Malformed GitHub response")
            yield from rows
            if len(rows) < 100:
                return
        raise ValueError("GitHub pagination limit")

    def verify_assets(self, catalog):
        approved = {
            r["release_id"]: r for r in catalog["releases"] if not r["withdrawn"]
        }
        approved.update(dict.fromkeys(catalog.get("legacy_tags", [])))
        if not approved:
            return
        tags = {r["name"]: r["commit"]["sha"] for r in self._pages("tags")}
        rows = {r["tag_name"]: r for r in self._pages("releases") if not r["draft"]}
        for tag, signed in approved.items():
            if tag == TAG or tag not in tags or tag not in rows:
                raise ValueError("Expected public release missing")
            trust = _release(rows[tag], tags[tag], signed, legacy=signed is None)[
                "trust"
            ]
            if trust != ("tuf" if signed else "pinned"):
                raise ValueError("Published tag or asset mismatch")

    def _assets(self):
        release = self._inventory(f"releases/tags/{TAG}")
        rid = release["id"]
        if (
            type(rid) is not int
            or rid <= 0
            or release["tag_name"] != TAG
            or release["draft"] is not False
            or release.get("immutable")
            or self._release_id not in (None, rid)
        ):
            raise ValueError("Unexpected metadata release")
        self._release_id = rid
        rows = release["assets"]
        if len(rows) >= 100:
            rows = list(self._pages(f"releases/{rid}/assets"))
        assets = {}
        for row in rows:
            name = row["name"]
            if (
                name in assets
                or row["state"] != "uploaded"
                or type(row["id"]) is not int
                or row["id"] <= 0
                or not re.fullmatch(r"sha256:[a-f0-9]{64}", row.get("digest") or "")
            ):
                raise ValueError("Incomplete or ambiguous upload")
            assets[name] = row
        if self._heads:
            self._check(assets, *self._heads)
        return assets

    def versions(self):
        return _numbers(self._assets(), "snapshot")

    @staticmethod
    def _check(assets, root_version, targets_version):
        for role, version in (("root", root_version), ("targets", targets_version)):
            if max(_numbers(assets, role), default=0) != version:
                raise ValueError("Offline publication changed or incomplete")

    def check_heads(self, root_version, targets_version):
        self._check(self._assets(), root_version, targets_version)
        self._heads = (root_version, targets_version)

    def _write(self, *, delete_id=None, name=None, data=None):
        # The API has no compare-and-swap. Delete only the observed timestamp
        # ID. Creation never replaces another asset on a name collision.
        if self.repo == LAB:
            if delete_id:
                subprocess.run(
                    [
                        "gh",
                        "api",
                        "--method",
                        "DELETE",
                        f"repos/{LAB}/releases/assets/{delete_id}",
                    ],
                    check=True,
                )
            else:
                with TemporaryDirectory() as work:
                    path = Path(work) / name
                    path.write_bytes(data)
                    subprocess.run(
                        ["gh", "release", "upload", TAG, str(path), "--repo", LAB],
                        check=True,
                    )
            return
        with self._authorized_client() as client:
            if delete_id:
                response = client.delete(f"{self.api}releases/assets/{delete_id}")
                expected = 204
            else:
                response = client.post(
                    f"https://uploads.github.com/repos/{PROJECT}/releases/{self._release_id}/assets",
                    params={"name": name},
                    content=data,
                    headers={"Content-Type": "application/json"},
                )
                expected = 201
            if response.status_code != expected:
                raise ValueError(f"GitHub write failed ({response.status_code})")

    def publish(
        self, snapshot_name, snapshot_bytes, timestamp_bytes, previous_timestamp_bytes
    ):
        """Reconcile a previously verified pair. Never sign or overwrite history."""
        if not self._heads:
            raise ValueError("Check offline metadata first")
        prior = json.loads(previous_timestamp_bytes)["signed"]
        version = prior["version"] + 1
        snapshot = json.loads(snapshot_bytes)["signed"]
        stamp = json.loads(timestamp_bytes)["signed"]
        if (
            snapshot_name != f"{version}.snapshot.json"
            or snapshot["version"] != version
            or stamp["version"] != version
            or snapshot["meta"]["targets.json"]["version"] != self._heads[1]
            or stamp["meta"]["snapshot.json"]["version"] != version
            or stamp["meta"]["snapshot.json"]["hashes"]["sha256"]
            != _digest(snapshot_bytes)[7:]
        ):
            raise ValueError("Unexpected online metadata")
        previous_name = f"{version - 1}.snapshot.json"
        previous_digest = "sha256:" + prior["meta"]["snapshot.json"]["hashes"]["sha256"]

        def inspect():
            assets = self._assets()
            if (
                any(
                    assets.get(name, {}).get("digest") != digest
                    for name, digest in self._offline.items()
                )
                or assets.get(previous_name, {}).get("digest") != previous_digest
                or max(_numbers(assets, "snapshot")) > version
                or len(assets)
                + int(snapshot_name not in assets)
                + int(STAMP not in assets)
                > 1000
            ):
                raise ValueError("Remote history or capacity conflict")
            current = assets.get(STAMP)
            staged = assets.get(snapshot_name)
            if staged and staged["digest"] != _digest(snapshot_bytes):
                raise ValueError("Immutable snapshot conflict")
            if not staged and (
                not current or current["digest"] != _digest(previous_timestamp_bytes)
            ):
                raise ValueError("Missing staging or changed timestamp")
            return staged, current

        staged, current = inspect()
        if not staged:
            self._write(name=snapshot_name, data=snapshot_bytes)
            staged, current = inspect()
        if not staged or self.read(snapshot_name) != snapshot_bytes:
            raise ValueError("Snapshot not publicly visible")
        staged, current = inspect()
        if not staged:
            raise ValueError("Missing staged snapshot")
        if current and current["digest"] == _digest(timestamp_bytes):
            if self.read(STAMP) != timestamp_bytes:
                raise ValueError("Timestamp not publicly visible")
            return
        if current:
            if (
                current["digest"] != _digest(previous_timestamp_bytes)
                or self.read(STAMP) != previous_timestamp_bytes
            ):
                raise ValueError("Timestamp changed")
            self._write(delete_id=current["id"])
            staged, current = inspect()
        if not staged or current:
            raise ValueError("Timestamp collision")
        self._write(name=STAMP, data=timestamp_bytes)
        if self.read(STAMP) != timestamp_bytes:
            raise ValueError("Timestamp not publicly visible")
