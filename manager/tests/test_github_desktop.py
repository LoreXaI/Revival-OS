"""GitHub catalog through the service, Qt worker and real QML. No network or hardware."""

import hashlib
import io
import json
import os
import tarfile
import time
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from revival_manager import service
from revival_manager import catalog
from revival_manager.catalog import CatalogError, public
from revival_manager.core import Journal
from revival_manager.desktop import Bridge, load


def _source(commit):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz", pax_headers={"comment": commit}) as tar:
        member = tarfile.TarInfo(f"Revival-OS-{commit}/README")
        member.size = 4
        tar.addfile(member, io.BytesIO(b"demo"))
    return buf.getvalue()


@pytest.fixture
def github(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", None)
    commit = "7" * 40
    source = _source(commit)
    kit = b"synthetic data"
    digest = hashlib.sha256(kit).hexdigest()
    pin = {
        "id": 1,
        "prerelease": True,
        "commit": commit,
        "assets": [
            {
                "name": "source.tar.gz",
                "size": len(source),
                "role": "source",
                "sha256": hashlib.sha256(source).hexdigest(),
            },
            {"name": "kit.tar", "size": len(kit), "role": "kit", "sha256": digest},
        ],
        "recipe": {
            "mode": "standard",
            "contract": 1,
            "kernel_release": "synthetic",
            "kit": "kit.tar",
            "kit_sha256": digest,
        },
    }
    releases = []

    def publish(tag, number, preview=False):
        releases.append(
            {
                "tag_name": tag,
                "name": f"Release {tag}",
                "id": number,
                "body": "mock",
                "draft": False,
                "prerelease": preview,
                "published_at": f"2026-01-{number:02d}T00:00:00Z",
                "assets": [
                    {"name": "kit.tar", "size": len(kit), "digest": "sha256:" + digest}
                ],
            }
        )

    publish("v1", 1, True)
    publish("v2", 2)
    publish("manager-v2", 3, True)
    calls = []

    def fetch(url):
        calls.append(url)
        if url.startswith(public._API + "releases?"):
            yield json.dumps(releases).encode()
        elif url.startswith(public._API + "tags?"):
            yield json.dumps(
                [{"name": r["tag_name"], "commit": {"sha": commit}} for r in releases]
            ).encode()
        elif url == public._SOURCE + commit:
            yield source
        elif url == public.DOWNLOADS + "v1/kit.tar":
            yield kit
        else:
            raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(public, "_PINS", {"v1": pin})
    monkeypatch.setattr(public, "github", fetch)
    monkeypatch.setattr(service, "CACHE", tmp_path / "cache")
    return Journal(tmp_path / "journal"), publish, calls


def test_service_rechecks_selected_channel_and_offline_cache(github, tmp_path):
    journal, _publish, calls = github
    settings = {
        "channel": "experimental",
        "kind": "firmware",
        "tag": "v1",
        "destination": str(tmp_path),
    }
    with pytest.raises(CatalogError, match="cache-miss"):
        service.perform(journal, "releases", {**settings, "offline": True})
    assert not calls

    progress = []
    first = service.perform(journal, "releases", settings, progress.append)
    assert first["kit"]["folder"] == journal.get("downloadFolder")
    assert progress[-1] == "kit.tar 100%"
    assert journal.events()[0]["state"] == "COMPLETED"
    before = len(calls)
    for changes in (
        {"channel": "stable"},
        {"kind": "manager"},
        {"tag": "v2", "channel": "stable"},
    ):
        with pytest.raises(CatalogError, match="selection-changed"):
            service.perform(
                journal, "releases", {**settings, **changes, "offline": True}
            )
        assert journal.events()[0]["state"] == "FAILED"
        assert journal.get("downloadFolder") == first["kit"]["folder"]
    saved = service.perform(journal, "releases", {**settings, "offline": True})
    assert saved["kit"]["descriptor_hash"] == first["kit"]["descriptor_hash"]
    assert saved["kit"]["folder"] != first["kit"]["folder"]
    assert len(calls) == before
    assert len(list(tmp_path.glob("Revival-download-*"))) == 2


def test_qml_preserves_downloaded_tag_across_refresh(github, tmp_path):
    journal, publish, calls = github
    app = QGuiApplication.instance()
    if app is None:
        QQuickStyle.setStyle("Basic")
        app = QGuiApplication([])
    bridge = Bridge(journal)
    engine = load(bridge)
    win = engine.rootObjects()[0]

    def read(key):
        value = win.property(key)
        return value.toVariant() if hasattr(value, "toVariant") else value

    def wait(success=True):
        for _ in range(500):
            app.processEvents()
            if not read("busy"):
                break
            time.sleep(0.01)
        assert not read("busy")
        assert read("failed") is not success, (read("status"), read("detail"))

    def choose(combo, index):
        assert combo.property("enabled")
        combo.setProperty("currentIndex", index)
        combo.activated.emit(index)
        wait()

    try:
        win.setProperty("en", True)
        win.go(2)
        QTest.qWait(60)
        channel = win.findChild(QObject, "channel")
        product = win.findChild(QObject, "product")
        win.setProperty("offline", True)
        win.refreshReleases("")
        wait(False)
        assert read("detail") == "cache-miss" and not calls
        win.setProperty("offline", False)
        choose(channel, 3)
        assert read("release")["tag"] == "v2"
        assert not read("release")["pinned"]
        selector = next(
            o
            for o in win.findChildren(QObject)
            if str(o.property("currentText")).startswith("v2 ")
        )
        choose(selector, 1)
        assert read("release")["tag"] == "v1"
        assert read("release")["pinned"]

        # A newer release arrives between selection and the download's refresh.
        publish("v3", 4)
        win.refreshReleases(str(tmp_path))
        wait()
        remote = read("remote")
        assert remote["download"]["tag"] == "v1"
        assert Path(remote["kit"]["folder"], "kit.json").is_file()
        assert read("release")["tag"] == "v1"
        assert selector.property("currentText").startswith("v1 ")
        choose(selector, 1)
        assert read("release")["tag"] == "v2"
        assert not read("status") and not read("detail")
        assert "download" not in read("remote") and "kit" not in read("remote")

        win.setProperty("offline", True)
        before = len(calls)
        choose(product, 1)
        assert read("release")["tag"] == "manager-v2"
        assert read("chosen") == 0 and "download" not in read("remote")
        choose(channel, 0)
        assert not read("release")
        assert "No release" in read("status")
        choose(product, 0)
        assert read("release")["tag"] == "v3"
        choose(channel, 2)
        assert read("release")["tag"] == "v1"
        assert len(calls) == before
    finally:
        bridge.pool.shutdown()
        win.close()
        del engine
