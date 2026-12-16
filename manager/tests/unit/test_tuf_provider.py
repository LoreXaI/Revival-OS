"""Simulated GitHub publication, never contacting GitHub or operating on a release."""

import hashlib
import importlib
import json
from pathlib import Path

import pytest
from tuf.api.exceptions import DownloadHTTPError

from revival_manager.catalog.public import _PINS


def signed(version, role, data):
    return json.dumps(
        {
            "signed": {
                "version": version,
                "meta": {
                    role + ".json": {
                        "version": version if role == "snapshot" else 1,
                        "hashes": {"sha256": hashlib.sha256(data).hexdigest()},
                    }
                },
            }
        }
    ).encode()


@pytest.fixture
def case(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools"))
    tool = importlib.import_module("tuf_provider")
    snapshot = signed(2, "targets", b"old")
    stamp = signed(2, "snapshot", snapshot)
    prior = signed(1, "snapshot", b"snapshot")
    assets = {
        "1.root.json": b"root",
        "1.targets.json": b"targets",
        "1.snapshot.json": b"snapshot",
        "timestamp.json": prior,
    }
    events = []
    provider = tool.Provider(lab=True)

    def serve(url):
        assert tool.LAB in url
        if url.startswith(provider.api):
            return json.dumps(
                {
                    "id": 33,
                    "tag_name": tool.TAG,
                    "draft": False,
                    "assets": [
                        {
                            "id": i + 1,
                            "name": n,
                            "digest": tool._digest(b),
                            "state": "uploaded",
                        }
                        for i, (n, b) in enumerate(assets.items())
                    ],
                }
            ).encode()
        name = url.split("/")[-1]
        if name not in assets:
            raise DownloadHTTPError("missing", 404)
        return assets[name]

    def write(*, delete_id=None, name=None, data=None):
        if delete_id:
            assert list(assets)[delete_id - 1] == tool.STAMP
            del assets[tool.STAMP]
            events.append("delete")
        else:
            assert name not in assets
            events.append(name)
            assets[name] = data

    monkeypatch.setattr(tool, "_get", serve)
    monkeypatch.setattr(provider, "_write", write)
    provider.check_heads(1, 1)
    return provider, assets, events, ("2.snapshot.json", snapshot, stamp, prior)


@pytest.mark.parametrize("cut", [1, 2, 3])
def test_resume_at_each_interruption(case, monkeypatch, cut):
    provider, assets, events, args = case
    write = provider._write

    def interrupt(**kwargs):
        write(**kwargs)
        if len(events) == cut:
            raise OSError("interrupted")

    monkeypatch.setattr(provider, "_write", interrupt)
    with pytest.raises(OSError):
        provider.publish(*args)
    assert provider.versions() == {1, 2}
    assert (provider.read("timestamp.json") is None) == (cut == 2)
    provider.publish(*args)
    provider.publish(*args)
    assert events == ["2.snapshot.json", "delete", "timestamp.json"]
    assert provider.read("timestamp.json") == args[2]
    assert assets["1.snapshot.json"] == b"snapshot"


@pytest.mark.parametrize(
    "file",
    [
        "timestamp.json",
        "1.snapshot.json",
        "2.snapshot.json",
        "3.snapshot.json",
        "2.root.json",
        "2.targets.json",
    ],
)
def test_conflicting_versions(case, file):
    provider, assets, events, args = case
    assets[file] = b"other"
    with pytest.raises(ValueError):
        provider.publish(*args)
    assert not events


def test_manual_publication_during_upload(case, monkeypatch):
    provider, assets, events, args = case
    write = provider._write

    def intervene(**kwargs):
        write(**kwargs)
        assets["timestamp.json"] = b"manual"

    monkeypatch.setattr(provider, "_write", intervene)
    with pytest.raises(ValueError):
        provider.publish(*args)
    assert events == ["2.snapshot.json"]
    assert assets["timestamp.json"] == b"manual"


def test_public_asset_changed(case, monkeypatch):
    provider, *_ = case
    pin = _PINS["v1.90"]
    item = pin["assets"][1]
    row = {
        "id": pin["id"],
        "tag_name": "v1.90",
        "draft": False,
        "prerelease": False,
        "body": "",
        "name": "",
        "published_at": "",
        "assets": [
            {
                "name": item["name"],
                "size": item["size"],
                "digest": "sha256:" + item["sha256"],
            }
        ],
    }
    tag = {"name": "v1.90", "commit": {"sha": pin["commit"]}}
    monkeypatch.setattr(provider, "_pages", lambda e: [tag if e == "tags" else row])
    catalog = {"releases": [], "legacy_tags": ["v1.90"]}
    provider.verify_assets(catalog)
    row["assets"][0]["size"] += 1
    with pytest.raises(ValueError):
        provider.verify_assets(catalog)
    row["assets"][0]["size"] -= 1
    tag["commit"]["sha"] = "0" * 40
    with pytest.raises(ValueError):
        provider.verify_assets(catalog)


def test_refuse_unapproved_surface(case, tmp_path):
    provider, *_ = case
    with pytest.raises(ValueError):
        provider.read("../other")
    with pytest.raises(ValueError):
        type(provider)(tmp_path / "not-read", lab=True)
    with pytest.raises(ValueError):
        type(provider)()._write(delete_id=1)


def test_same_version_targets_replaced(case, monkeypatch):
    provider, assets, events, args = case
    provider.read("1.targets.json")
    write = provider._write

    def intervene(**kwargs):
        write(**kwargs)
        assets["1.targets.json"] = b"changed"

    monkeypatch.setattr(provider, "_write", intervene)
    with pytest.raises(ValueError):
        provider.publish(*args)
    assert events == ["2.snapshot.json"]
    assert assets["timestamp.json"] == args[3]


def test_transport_methods_and_redirect_rejection(case, monkeypatch, tmp_path):
    import httpx

    provider, *_ = case
    token = tmp_path / "synthetic"
    token.write_text("test-only")
    writer = type(provider)(token)
    writer._release_id = 123
    seen = []

    def respond(request):
        assert request.headers["Authorization"] == "Bearer test-only"
        seen.append((request.method, request.url.host, request.url.path))
        if request.method == "POST":
            assert request.url.params["name"] == "timestamp.json"
            return httpx.Response(201)
        if request.method == "DELETE":
            return httpx.Response(204)
        return httpx.Response(302, headers={"Location": "https://example.invalid/"})

    client = httpx.Client
    monkeypatch.setattr(
        httpx, "Client", lambda **k: client(transport=httpx.MockTransport(respond), **k)
    )
    writer._write(delete_id=99)
    writer._write(name="timestamp.json", data=b"data")
    with pytest.raises(ValueError, match="302"):
        writer.versions()
    assert seen == [
        ("DELETE", "api.github.com", "/repos/LoreXaI/Revival-OS/releases/assets/99"),
        ("POST", "uploads.github.com", "/repos/LoreXaI/Revival-OS/releases/123/assets"),
        (
            "GET",
            "api.github.com",
            "/repos/LoreXaI/Revival-OS/releases/tags/manager-catalog-v1",
        ),
    ]
