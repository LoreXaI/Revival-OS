"""GitHub release discovery with separately authenticated download policy."""

import hashlib
import json
import shutil
import tarfile
import tempfile
from copy import deepcopy
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

from . import Catalog, CatalogError, _atomic, _blob, _guard
from .distribution import distribution
from .manifest import HERE
from .transport import DOWNLOADS, Repository, github

_API = "https://api.github.com/repos/LoreXaI/Revival-OS/"
_SOURCE = "https://codeload.github.com/LoreXaI/Revival-OS/tar.gz/"
_PINS = json.loads((HERE / "public-pins.json").read_bytes())


def _pages(endpoint):
    rows = []
    remaining = 8 * 1024 * 1024
    for page in range(1, 21):
        data = bytearray()
        for block in github(f"{_API}{endpoint}?per_page=100&page={page}"):
            remaining -= len(block)
            if remaining < 0:
                raise CatalogError("catalog-size")
            data.extend(block)
        batch = json.loads(data)
        if not isinstance(batch, list) or not all(
            isinstance(item, dict) for item in batch
        ):
            raise CatalogError("github-response")
        rows.extend(batch)
        if len(batch) < 100:
            return rows
    raise CatalogError("catalog-size")


def _release(
    row: dict, commit: str, signed: dict | None = None, *, legacy=True
) -> dict:
    tag = row["tag_name"]
    if not isinstance(tag, str) or type(row["prerelease"]) is not bool:
        raise CatalogError("github-response")
    kind = "manager" if tag.startswith("manager-") else "firmware"
    pin = _PINS.get(tag) if legacy else None
    if signed is not None and signed["kind"] == kind:
        pin = distribution(signed)
    matches = bool(
        pin
        and commit == pin["commit"]
        and (
            row["prerelease"] == (signed["channel"] != "stable")
            if signed
            else row["id"] == pin["id"] and row["prerelease"] == pin["prerelease"]
        )
    )
    expected = {a["name"]: a for a in pin["assets"]} if matches else {}
    assets = []
    if matches and signed is None:
        assets.append(dict(expected["source.tar.gz"], pinned=True))
    for raw in row["assets"]:
        name = raw["name"]
        if not isinstance(name, str) or type(raw["size"]) is not int or raw["size"] < 0:
            raise CatalogError("github-response")
        baseline = expected.get(name)
        digest = str(raw.get("digest") or "").removeprefix("sha256:")
        pinned = bool(
            baseline
            and (signed is not None or baseline["role"] != "source")
            and baseline["size"] == raw["size"]
            and raw.get("digest") == "sha256:" + baseline["sha256"]
        )
        assets.append(
            {
                "name": name,
                "size": raw["size"],
                "sha256": digest,
                "pinned": pinned,
                "role": baseline["role"] if pinned else "unknown",
            }
        )
    pinned = (
        matches
        and len(assets) == len(expected)
        and {a["name"] for a in assets} == expected.keys()
        and all(a["pinned"] for a in assets)
    )
    return {
        "tag": tag,
        "name": str(row["name"] or tag)[:256],
        "notes": signed["notes"]
        if signed and pinned
        else str(row["body"] or "")[:16384],
        "kind": kind,
        "trust": ("tuf" if signed else "pinned") if pinned else "unverified",
        "published_at": signed["published_at"]
        if signed and pinned
        else str(row["published_at"]),
        "prerelease": row["prerelease"],
        "commit": commit,
        "pinned": pinned,
        "assets": assets,
    }


def _digest(path: Path):
    sha = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(1024 * 1024):
            sha.update(chunk)
    return sha.hexdigest()


def _prepare_source(folder: Path, commit: str, recipe: dict | None):
    # Codeload wraps every entry in a commit-specific directory. Rewrite the
    # verified archive without that directory. Nothing is extracted or run.
    source = folder / "source.tar"
    prefix = "Revival-OS-" + commit
    budget = 128 * 1024 * 1024
    with (
        tarfile.open(folder / "source.tar.gz", "r:gz") as archive,
        tarfile.open(
            source, "x", format=tarfile.PAX_FORMAT, pax_headers={"comment": commit}
        ) as target,
    ):
        if archive.pax_headers.get("comment") != commit:
            raise CatalogError("source-commit")
        for member in archive:
            if member.isdir() and member.name == prefix:
                continue
            budget -= member.size
            path = PurePosixPath(member.name)
            if (
                not member.name.startswith(prefix + "/")
                or ".." in path.parts
                or budget < 0
                or not (member.isfile() or member.isdir() or member.issym())
            ):
                raise CatalogError("source-layout")
            member.name = member.name[len(prefix) + 1 :]
            member.pax_headers = {}
            target.addfile(
                member, archive.extractfile(member) if member.isfile() else None
            )
    if recipe and ("kit" not in recipe or (folder / recipe["kit"]).is_file()):
        config = dict(
            recipe, source=source.name, source_sha256=_digest(source), commit=commit
        )
        (folder / "kit.json").write_text(
            json.dumps(config, indent=2) + "\n", encoding="utf-8"
        )


class _Transport(Repository):
    def __init__(self, offline_dir, item, progress):
        super().__init__(None, offline_dir)
        self.item = item
        self.progress = progress

    def _fetch(self, url):
        if self.offline or not url.startswith((_SOURCE, DOWNLOADS)):
            raise CatalogError("unexpected-source")
        received = 0
        milestone = 5
        for chunk in github(url):
            received += len(chunk)
            percent = received * 100 // self.item["size"]
            if milestone <= percent < 100:
                self.progress(f"{self.item['name']} {percent}%")
                milestone = percent + 5
            yield chunk


class PublicCatalog:
    """Browse public releases. Export only the reviewed, byte-pinned set."""

    def __init__(self, cache_dir: Path, *, tuf_cache_dir: Path | None = None):
        self._catalog = Catalog(tuf_cache_dir or cache_dir)
        self._signed = {}
        self._revision = None
        self._dir = Path(cache_dir) / "github-v1"
        self.last_sync = None
        self._rows = []

    @property
    def tuf_enabled(self):
        return self._catalog.enrolled

    def _recheck(self):
        if self.tuf_enabled:
            self._catalog.refresh(offline=True)
            if self._catalog.revision != self._revision:
                raise CatalogError("selection-changed")

    def refresh(self, offline: bool = False) -> list[dict]:
        self._rows = []
        with _guard(self._dir):
            if self.tuf_enabled:
                catalog = self._catalog.refresh(offline=offline)
                self._signed = {r["release_id"]: r for r in catalog}
                self._revision = self._catalog.revision
            index = self._dir / "index.json"
            if offline:
                if not index.is_file():
                    raise CatalogError("cache-miss")
                data = json.loads(index.read_bytes())
            else:
                data = {
                    "releases": _pages("releases"),
                    "tags": _pages("tags"),
                    "at": datetime.now(UTC).isoformat(),
                }
            tags = {t["name"]: t["commit"]["sha"] for t in data["tags"]}
            releases = [
                _release(
                    r,
                    tags.get(r["tag_name"], ""),
                    self._signed.get(r["tag_name"]),
                    legacy=not self.tuf_enabled
                    or r["tag_name"] in self._catalog.legacy_tags,
                )
                for r in data["releases"]
                if not r["draft"] and r["tag_name"] != "manager-catalog-v1"
            ]
            if len({r["tag"] for r in releases}) != len(releases):
                raise CatalogError("duplicate-release")
            if not offline:
                with _atomic(index) as output:
                    output.write(json.dumps(data).encode())
            self.last_sync = data["at"]
            self._rows = sorted(releases, key=lambda r: r["published_at"], reverse=True)
            return deepcopy(self._rows)

    def list(self, channel="latest", kind="firmware"):
        if channel not in (
            "stable",
            "latest",
            "experimental",
            "archive",
        ) or kind not in ("firmware", "manager"):
            raise CatalogError("invalid-channel")
        rows = [r for r in self._rows if r["kind"] == kind]
        if channel == "latest":
            rows = rows[:1]
        elif channel != "archive":
            rows = [r for r in rows if r["prerelease"] == (channel == "experimental")]
        return deepcopy(rows)

    def download(
        self,
        tag: str,
        destination: Path,
        *,
        asset=None,
        offline=False,
        progress=lambda step: None,
    ) -> dict:
        if not any(r["tag"] == tag and r["pinned"] for r in self._rows):
            raise CatalogError("unpinned-release")
        # No URL, filename or executable instruction ever comes from the API.
        signed = self._signed.get(tag)
        pin = distribution(signed) if signed else _PINS[tag]
        selected = [a for a in pin["assets"] if asset is None or asset == a["name"]]
        if not selected:
            raise CatalogError("unknown-asset")
        dest = Path(destination).absolute()
        with _guard(self._dir):
            self._recheck()
            if dest.exists() or dest.is_symlink():
                raise CatalogError("destination-exists")
            dest.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
                stage = Path(temp) / "files"
                stage.mkdir(mode=0o700)
                for item in selected:
                    url = (
                        _SOURCE + pin["commit"]
                        if signed is None and item["role"] == "source"
                        else DOWNLOADS + tag + "/" + item["name"]
                    )
                    progress(item["name"])
                    path = _blob(
                        self._catalog.blobs if signed else self._dir / "blobs",
                        item["sha256"],
                        item["size"],
                        url,
                        _Transport(self._dir if offline else None, item, progress),
                    )
                    output = stage / item["name"]
                    shutil.copyfile(path, output)
                    if _digest(output) != item["sha256"]:
                        raise CatalogError("digest-mismatch")
                    progress(f"{item['name']} 100%")
                self._recheck()
                if signed:
                    recipe = pin.get("recipe")
                    if (
                        recipe
                        and (stage / recipe["source"]).is_file()
                        and ("kit" not in recipe or (stage / recipe["kit"]).is_file())
                    ):
                        (stage / "kit.json").write_text(
                            json.dumps(recipe, indent=2), encoding="utf-8"
                        )
                elif (stage / "source.tar.gz").exists():
                    _prepare_source(stage, pin["commit"], pin.get("recipe"))
                files = sorted(str(dest / file.name) for file in stage.iterdir())
                stage.rename(dest)
        return {
            "tag": tag,
            "directory": str(dest),
            "files": files,
            "commit": pin["commit"],
            "trust": "tuf" if signed else "pinned",
        }
