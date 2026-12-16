"""Authenticated, read-only firmware catalog. No kit execution or extraction."""

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from ..device import PROFILE

import httpx
from filelock import FileLock
from packaging.version import Version
from tuf.api import exceptions
from tuf.ngclient import Updater

from .bootstrap import PROJECT_ROOT as _PROJECT_ROOT
from .manifest import HERE, MAX_CATALOG, CatalogError, compatible, parse_catalog
from .transport import DOWNLOADS, METADATA, Repository

# An approved bootstrap must arrive in a reviewed Manager build. No path,
# network response or user setting can enable the fixture for real releases.
_FIXTURE = HERE / "fixture"


@contextmanager
def _atomic(path: Path):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        try:
            yield handle
            handle.flush()
            os.fsync(handle.fileno())
            handle.close()
            temp.replace(path)
        finally:
            handle.close()
            temp.unlink(missing_ok=True)


def _blob(directory: Path, digest: str, size: int, url: str, repo: Repository) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / digest
    if path.is_file() and not path.is_symlink() and path.stat().st_size == size:
        check = hashlib.sha256()
        with path.open("rb") as cached:
            while chunk := cached.read(1024 * 1024):
                check.update(chunk)
        if check.hexdigest() == digest:
            return path
    if repo.offline:
        raise CatalogError("cache-miss")
    with _atomic(path) as output:
        check = hashlib.sha256()
        for chunk in repo.fetch(url):
            if output.tell() + len(chunk) > size:
                raise CatalogError("size-mismatch")
            check.update(chunk)
            output.write(chunk)
        if output.tell() != size or check.hexdigest() != digest:
            raise CatalogError("digest-mismatch")
    return path


@contextmanager
def _guard(directory):
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with FileLock(directory / "catalog.lock", timeout=10):
            yield
    except exceptions.ExpiredMetadataError as error:
        raise CatalogError("expired") from error
    except exceptions.RepositoryError as error:
        raise CatalogError("untrusted-metadata") from error
    except exceptions.DownloadError as error:
        code = "access-limited" if str(error) == "rate-limit-or-denied" else "download-failed"
        raise CatalogError(code) from error
    except httpx.HTTPError as error:
        raise CatalogError("network") from error
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CatalogError("cache-or-metadata") from error


class Catalog:
    def __init__(self, cache_dir: Path, *, demo: bool = False):
        self._fixture = _FIXTURE if demo else None
        self._dir = Path(cache_dir) / ("fixture-v1" if demo else "project-v1")
        self.last_sync: str | None = None
        self._releases: list[dict] = []

        self.revision = None
        self.legacy_tags = frozenset()

    @property
    def enrolled(self):
        return self._fixture is None and _PROJECT_ROOT is not None

    @property
    def blobs(self):
        return self._dir / "blobs"

    def refresh(self, offline: bool = False) -> list[dict]:
        self._releases.clear()
        with _guard(self._dir):
            self._refresh(offline)
            return deepcopy(self._releases)

    def _refresh(self, offline: bool):
        bootstrap = (self._fixture / "1.root.json").read_bytes() if self._fixture else _PROJECT_ROOT
        if not bootstrap:
            raise CatalogError("no-project-root")
        metadata = self._dir / "metadata"
        state = self._dir / "sync.json"
        previous = json.loads(state.read_bytes()) if state.exists() else None
        if offline and not previous:
            raise CatalogError("cache-miss")
        repo = Repository(self._fixture, metadata if offline else None)
        updater = Updater(str(metadata), METADATA, fetcher=repo, bootstrap=bootstrap)
        updater.refresh()
        target = updater.get_targetinfo("catalog.json")
        if not target or target.length > MAX_CATALOG or "sha256" not in target.hashes:
            raise CatalogError("missing-catalog")
        digest = target.hashes["sha256"]
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise CatalogError("invalid-digest")
        path = _blob(self._dir / "blobs", digest, target.length,
                     METADATA + digest + ".catalog.json", repo)
        raw = path.read_bytes()
        target.verify_length_and_hashes(raw)
        catalog = parse_catalog(raw)
        revision = catalog["metadata_version"]
        if previous:
            if (previous["version"] > revision or
                    (previous["version"] == revision and previous["digest"] != digest)):
                raise CatalogError("stale-catalog")
            if offline and previous["digest"] != digest:
                raise CatalogError("incomplete-sync")
        if offline:
            self.last_sync = previous["at"]
        else:
            now = datetime.now(timezone.utc).isoformat()
            with _atomic(state) as output:
                output.write(json.dumps({"at": now, "version": revision, "digest": digest}).encode())
            self.last_sync = now
        self.revision = revision
        self.legacy_tags = frozenset(catalog.get("legacy_tags", []))
        self._releases = [r for r in catalog["releases"] if not r["withdrawn"]]

    def select(self, operation: str = "build", *, channel: str = "stable",
               model: str = PROFILE["model"], profile: str = PROFILE["id"],
               current: str | None = None, release_id: str | None = None,
               role: str | None = None) -> dict | None:
        if operation == "rollback" and not release_id:
            return None
        candidates = (r for r in self._releases
                      if (release_id is None or r["release_id"] == release_id)
                      and compatible(r, operation, channel, model, profile,
                                     current, bool(self._fixture), role))
        return deepcopy(max(candidates, key=lambda r: (Version(r["version"]), r["published_at"]),
                            default=None))

    def fetch(self, release_id: str, asset_id: str, *, offline: bool = False) -> Path:
        with _guard(self._dir):
            # Recheck expiry, withdrawals and the exact selected digest against
            # the last successful sync, including updates from another process.
            asset = self._asset(release_id, asset_id)
            self._releases.clear()
            self._refresh(True)
            if self._asset(release_id, asset_id) != asset:
                raise CatalogError("selection-changed")
            url = DOWNLOADS + release_id + "/" + asset["name"]
            repo = Repository(self._fixture, self._dir / "metadata" if offline else None)
            return _blob(self._dir / "blobs", asset["sha256"], asset["size"], url, repo)

    def _asset(self, release_id: str, asset_id: str):
        for release in self._releases:
            if release["release_id"] == release_id and release["kind"] == "firmware":
                for asset in release["artifacts"]:
                    if asset["id"] == asset_id:
                        return asset
        raise CatalogError("unknown-asset")
