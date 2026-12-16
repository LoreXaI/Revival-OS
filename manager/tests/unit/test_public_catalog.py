"""Public catalog tests never require GitHub access."""

import hashlib
import io
import json
import tarfile
from copy import deepcopy
from pathlib import Path

import pytest

from revival_manager import catalog
from revival_manager.catalog import CatalogError, public

COMMIT = "a" * 40


def archive(commit=COMMIT):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", pax_headers={"comment": commit}) as tar:
        member = tarfile.TarInfo(f"Revival-OS-{commit}/kit/README.md")
        member.size = 3
        tar.addfile(member, io.BytesIO(b"kit"))
    return buf.getvalue()


@pytest.fixture
def repo(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", None)
    requests = []
    data = {"source.tar.gz": archive(), "test-kit.tar": b"data"}
    assets = [
        {
            "name": name,
            "role": role,
            "size": len(data[name]),
            "sha256": hashlib.sha256(data[name]).hexdigest(),
        }
        for name, role in [("source.tar.gz", "source"), ("test-kit.tar", "kit")]
    ]
    pin = {
        "id": 14,
        "commit": COMMIT,
        "prerelease": False,
        "assets": assets,
        "recipe": {"mode": "standard", "contract": 1, "kit": "test-kit.tar"},
    }
    monkeypatch.setattr(public, "_PINS", {"v2": pin})
    rows = []
    for day, tag in enumerate(["v2", "v3-beta", "manager-v9", "v4-draft"], 1):
        rows.append(
            {
                "tag_name": tag,
                "id": 13 + day,
                "draft": "draft" in tag,
                "prerelease": "beta" in tag,
                "name": tag,
                "body": "notes",
                "published_at": f"2026-01-{day:02d}T00:00:00Z",
                "assets": [
                    {
                        "name": "test-kit.tar",
                        "size": 4,
                        "digest": "sha256:" + assets[1]["sha256"],
                        "browser_download_url": "https://invalid.invalid/never",
                    }
                ],
            }
        )
    tags = [{"name": r["tag_name"], "commit": {"sha": COMMIT}} for r in rows]

    def github(url):
        requests.append(url)
        if url.startswith(public._API + "releases?"):
            yield json.dumps(rows).encode()
        elif url.startswith(public._API + "tags?"):
            yield json.dumps(tags).encode()
        elif url == public._SOURCE + COMMIT:
            yield data["source.tar.gz"]
        elif url == public.DOWNLOADS + "v2/test-kit.tar":
            yield data["test-kit.tar"]
        else:
            pytest.fail("unexpected URL")

    monkeypatch.setattr(public, "github", github)
    return public.PublicCatalog(tmp_path), rows, tags, requests, data


def test_discovery_channels(repo, tmp_path):
    cat, _rows, _tags, requests, _data = repo
    assert len(cat.refresh()) == 3
    assert cat.list("stable")[0]["pinned"]
    assert cat.list("latest")[0]["tag"] == "v3-beta"
    assert cat.list("experimental")[0]["tag"] == "v3-beta"
    assert len(cat.list("archive")) == 2
    assert cat.list("archive", "manager")[0]["tag"] == "manager-v9"
    assert not cat.list("latest")[0]["pinned"]
    with pytest.raises(CatalogError, match="unpinned-release"):
        cat.download("v3-beta", tmp_path / "future")
    with pytest.raises(CatalogError, match="unknown-asset"):
        cat.download("v2", tmp_path / "invalid", asset="../unexpected")
    with pytest.raises(CatalogError, match="invalid-channel"):
        cat.list("other")
    assert len(requests) == 2


@pytest.mark.parametrize(
    "change", ["tag", "id", "digest", "extra", "missing", "channel", "size"]
)
def test_changed_release_blocked(repo, tmp_path, change):
    cat, rows, tags, requests, _data = repo
    row = rows[0]
    if change == "tag":
        tags[0]["commit"]["sha"] = "b" * 40
    elif change == "id":
        row["id"] += 1
    elif change == "digest":
        row["assets"][0]["digest"] = "sha256:" + "0" * 64
    elif change == "extra":
        row["assets"].append(deepcopy(row["assets"][0]))
    elif change == "missing":
        row["assets"] = []
    elif change == "channel":
        row["prerelease"] = True
    else:
        row["assets"][0]["size"] = 15
    cat.refresh()
    with pytest.raises(CatalogError, match="unpinned-release"):
        cat.download("v2", tmp_path / "output")
    assert len(requests) == 2


def test_export_and_offline(repo, tmp_path):
    cat, _rows, _tags, requests, _data = repo
    with pytest.raises(CatalogError, match="cache-miss"):
        cat.refresh(offline=True)
    cat.refresh()
    out = tmp_path / "folder with spaces"
    events = []
    report = cat.download("v2", out, progress=events.append)
    assert report["trust"] == "pinned"
    assert events[-1] == "test-kit.tar 100%"
    assert len(report["files"]) == 4
    cfg = json.loads((out / "kit.json").read_bytes())
    assert cfg["commit"] == COMMIT
    assert (
        hashlib.sha256((out / "source.tar").read_bytes()).hexdigest()
        == cfg["source_sha256"]
    )
    with tarfile.open(out / "source.tar") as tar:
        assert tar.pax_headers["comment"] == COMMIT
        assert tar.extractfile("kit/README.md").read() == b"kit"
    with pytest.raises(CatalogError, match="destination-exists"):
        cat.download("v2", out)
    again = public.PublicCatalog(tmp_path)
    again.refresh(offline=True)
    assert again.last_sync == cat.last_sync
    files = again.download(
        "v2", tmp_path / "again", asset="test-kit.tar", offline=True
    )["files"]
    assert len(files) == 1
    assert Path(files[0]).read_bytes() == b"data"
    assert len(requests) == 4
    (
        tmp_path / "github-v1" / "blobs" / hashlib.sha256(b"data").hexdigest()
    ).write_bytes(b"evil")
    with pytest.raises(CatalogError, match="cache-miss"):
        again.download("v2", tmp_path / "changed", offline=True)
    assert not (tmp_path / "changed").exists()
    assert len(requests) == 4


def test_altered_payload_cannot_publish(repo, tmp_path):
    cat, _rows, _tags, _requests, data = repo
    cat.refresh()
    data["test-kit.tar"] = b"evil"
    with pytest.raises(CatalogError, match="digest-mismatch"):
        cat.download("v2", tmp_path / "out")
    assert not (tmp_path / "out").exists()


def test_source_commit_mismatch(tmp_path):
    (tmp_path / "source.tar.gz").write_bytes(archive("f" * 40))
    with pytest.raises(CatalogError, match="source-commit"):
        public._prepare_source(tmp_path, COMMIT, None)


def test_pins_consistent():
    for pin in public._PINS.values():
        assets = {a["name"]: a for a in pin["assets"]}
        assert len(assets) == len(pin["assets"])
        assert assets["source.tar.gz"]["role"] == "source"
        for name, asset in assets.items():
            assert Path(name).name == name and "\\" not in name
            assert len(bytes.fromhex(asset["sha256"])) == 32 and asset["size"] > 0
        if pin.get("recipe", {}).get("kit"):
            recipe = pin["recipe"]
            assert assets[recipe["kit"]]["sha256"] == recipe["kit_sha256"]


def test_bootstrap_disallows_old_pins_without_verified_cache(repo, tmp_path, monkeypatch):
    legacy, _, _, requests, _ = repo
    assert not legacy.tuf_enabled
    legacy.refresh()
    assert legacy.list("stable")[0]["pinned"]
    before = len(requests)
    monkeypatch.setattr(
        catalog, "_PROJECT_ROOT", (catalog._FIXTURE / "1.root.json").read_bytes()
    )
    enrolled = public.PublicCatalog(tmp_path)
    assert enrolled.tuf_enabled
    with pytest.raises(CatalogError, match="cache-miss"):
        enrolled.refresh(offline=True)
    assert enrolled.list("archive") == []
    assert len(requests) == before
