"""Capture the Qt desktop from manager/ with a disposable inventory.

Set QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software QT_SCALE_FACTOR=1
and PYTHONPATH=src. Use the Manager environment with Noto Sans installed.
No network or NAS actions.
"""

import argparse
import tempfile
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from revival_manager.catalog.public import _PINS
from revival_manager.core import Journal
from revival_manager.desktop import Bridge, load
from revival_manager.device import inventory
from revival_manager.kit.guided import inspect_folder


def capture(app, temp, english, workloads_only=False):
    journal = Journal(temp)
    journal.put("en", english)
    bridge = Bridge(journal)
    engine = load(bridge)
    window = engine.rootObjects()[0]
    window.resize(1280, 860)
    suffix = "-en" if english else ""
    target = Path("docs/screenshots")

    def shot(name):
        QTest.qWait(170)
        frame = window.grabWindow()
        assert frame.width() == 1280 and frame.height() == 860
        assert frame.save(str(target / (name + suffix + ".png")))

    def goto(page):
        window.go(page)
        QTest.qWait(75)

    def workloads():
        window.setProperty("device", inventory("TS-419P+", "192.168.10.11", "Revival", "1.91-rc1"))
        goto(3)
        panel = window.findChild(QObject, "residentPanel")
        bridge.finished.emit("resident", {"activity": {
            "status": "running", "job": "raid-check", "signal": "maintenance",
            "md_action": "check", "sample_age": 30, "check_kib_s": 19456,
            "jobs": [
                {"job": "smart-short", "state": "scheduled", "next_event": 1797645600},
                {"job": "smart-long", "state": "pending", "reason": "busy"},
                {"job": "raid-check", "state": "running", "percent": 72},
            ],
        }}, "")
        panel.setProperty("readAt", "2026-12-18 17:20:30")
        assert window.findChild(QObject, "nasActivity").property("visible")
        shot("nas-activity")
        panel.clearReview()
        bridge.finished.emit("resident", {"app": {
            "id": "media", "name": "Revival Media", "version": "1.1.0", "abi": "armv5",
            "current_version": "1.0.0", "profile": "readymedia-v1",
            "declared_work": {"default": "ordinary", "workloads": {"scanner": "background"}},
        }, "sha256": "a" * 64}, "")
        assert window.findChild(QObject, "declaredWork").property("visible")
        shot("declared-work")

    try:
        # Keep host paths synthetic too, without changing the app or the filesystem.
        engine.rootContext().setContextProperty("homeFolder", "/home/demo")
        if workloads_only:
            workloads()
            return
        editor = window.findChild(QObject, "editor")
        editor.open()
        shot("inventory")
        editor.close()
        window.setProperty(
            "device", inventory("TS-419P+", "192.168.10.11", "Revival", "1.90")
        )
        shot("hardware")
        window.setProperty(
            "device", inventory("TS-419P+", "192.168.10.11", "QTS", "4.0.1")
        )
        goto(1)
        shot("install")
        window.setProperty(
            "device", inventory("TS-419P+", "192.168.10.11", "Revival", "1.90")
        )
        for page, name in [
            (4, "recovery"),
            (7, "settings"),
            (3, "resident"),
        ]:
            goto(page)
            shot(name)
        assert window.findChild(QObject, "residentPanel").property("available")
        goto(2)
        assert window.findChild(QObject, "residentPanel").property("available")
        shot("verify")
        tag = "v1.90"
        item = {
            **_PINS[tag],
            "name": "Revival OS 1.90",
            "tag": tag,
            "published_at": "2026-12-16",
            "pinned": True,
        }
        window.setProperty("remote", {"items": [item]})
        shot("catalog")
        goto(5)
        folder = Path("dist/local-releases/preview-2").resolve()
        if folder.is_dir():
            meta = inspect_folder(folder)
            meta["folder"] = "/home/demo/Revival/preview-2"
            window.setProperty("releaseData", meta)
        shot("prepare")
        wizard = window.findChild(QObject, "quickWizard")
        wizard.setProperty("step", 1)

        def fill(item: QQuickItem):
            field = item.property("placeholderText")
            if field in ("Nome breve, es. casa", "Short name, e.g. home"):
                item.setProperty("text", "home" if english else "casa")
            if field in ("MAC · LAN 1", "MAC · LAN 2"):
                item.setProperty("text", "02:00:00:00:00:0" + field[-1])
            for child in item.childItems():
                fill(child)

        fill(window.contentItem())
        shot("identity")
        window.setProperty("updateMode", True)
        shot("update")
        window.setProperty("updateMode", False)
        wizard.setProperty("step", 2)
        shot("vault")
        workloads()
    finally:
        window.close()
        bridge.pool.shutdown()
        del engine
        app.processEvents()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workloads-only", action="store_true")
    args = parser.parse_args()
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication([])
    app.setFont(QFont("Noto Sans"))
    for english in (False, True):
        with tempfile.TemporaryDirectory() as work:
            capture(app, work, english, args.workloads_only)
