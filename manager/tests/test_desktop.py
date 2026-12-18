import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from pathlib import Path

from PySide6.QtCore import QObject, Qt, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuickControls2 import QQuickStyle
from PySide6.QtTest import QTest

from revival_manager import catalog
from revival_manager.core import Journal
from revival_manager.desktop import Bridge, load


def test_desktop(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", None)
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    bridge = Bridge(Journal(tmp_path))
    engine = load(bridge)
    win = engine.rootObjects()[0]
    win.resize(1280, 860)

    def shot(name):
        QTest.qWait(100)
        frame = win.grabWindow()
        assert not frame.isNull()
        if path := os.environ.get("SCREENSHOTS"):
            assert frame.save(str(Path(path) / (name + ".png")))

    def wait():
        for _ in range(500):
            app.processEvents()
            __import__("time").sleep(0.015)
            if not win.property("busy"):
                return
        raise AssertionError("timeout")

    for lang in ("it", "en"):
        win.setProperty("en", lang == "en")
        if lang == "en":
            win.resize(1024, 700)
        for i in range(8):
            win.go(i)
            shot(lang + str(i))
            if i == 0:
                win.findChild(QObject, "help").forceActiveFocus()
                QTest.keyClick(win, Qt.Key_Space)
                shot(lang + "-help")
                popup = win.findChild(QObject, "overlayHelp")
                assert popup.property("visible")
                QTest.keyClick(win, Qt.Key_Escape)
                QTest.qWait(80)
                assert not popup.property("visible")
    win.go(0)
    evidence = win.findChild(QObject, "hardwareEvidence")
    assert evidence.property("visible")
    win.setProperty("device", {"model": "Other", "matched": False})
    assert not evidence.property("visible")
    win.setProperty(
        "device", {"system": "Revival", "matched": True, "address": "192.168.10.11"}
    )
    shortcut = win.findChild(QObject, "overviewNasActivity")
    assert shortcut.property("visible")
    shortcut.forceActiveFocus()
    QTest.keyClick(win, Qt.Key_Space)
    assert win.property("page") == 3
    read = win.findChild(QObject, "readNasActivity")
    assert read.property("visible") and not read.property("enabled")
    bridge.finished.emit(
        "resident",
        {
            "activity": {
                "status": "running",
                "job": "raid-check",
                "signal": "maintenance",
                "sample_age": 30,
                "check_kib_s": 8192,
                "jobs": [
                    {
                        "job": "raid-check",
                        "state": "running",
                        "overdue": True,
                        "percent": 42,
                        "last_verified": "mismatch",
                    },
                    {
                        "job": "smart-short",
                        "state": "pending",
                        "next_event": 1797400000,
                    },
                ],
            }
        },
        "",
    )
    activity = win.findChild(QObject, "nasActivity")
    assert activity.property("visible")
    assert "RAID check · Running 42% · overdue" in activity.property("text")
    assert "last verified result mismatch" in activity.property("text")
    assert "8192 KiB/s" in activity.property("text")
    assert "Managed by Linux" in activity.property("text")
    assert "Pending · RAID check running · reconsider from" in activity.property("text")
    shot("activity")
    bridge.finished.emit(
        "resident",
        {
            "activity": {
                "status": "deferred",
                "reason": "storage_protection",
                "jobs": [
                    {"job": "smart-long", "state": "observing", "smart_passed": 1}
                ],
                "sample_expired": True,
                "sample_age": 480,
            }
        },
        "",
    )
    assert "Expired sample" in activity.property("text")
    assert "tests passed this cycle 1/2" in activity.property("text")
    win.setProperty("en", False)
    assert "Campione scaduto" in activity.property("text")
    assert "lettura completata" in win.property("status")
    assert "protezione storage attiva" in activity.property("text")
    bridge.finished.emit(
        "resident",
        {
            "activity": {
                "status": "deferred",
                "md_action": "frozen",
                "jobs": [
                    {
                        "job": "smart-long",
                        "state": "pending",
                        "reason": "recovered",
                        "smart_passed": 1,
                    }
                ],
            }
        },
        "",
    )
    assert "Sincronizzazione sospesa" in activity.property("text")
    assert "test superati nel turno 1/2 · turno recuperato" in activity.property("text")
    win.setProperty("en", True)
    assert "Sync suspended" in activity.property("text")
    assert "tests passed this cycle 1/2 · missed slot carried forward" in activity.property("text")
    win.setProperty("offline", True)
    assert not activity.property("visible") and not read.property("visible")
    win.setProperty("offline", False)
    assert not activity.property("visible")
    bridge.finished.emit(
        "resident",
        {
            "app": {
                "id": "media",
                "name": "Media",
                "version": "1.1.0",
                "abi": "arm",
                "declared_work": {
                    "default": "ordinary",
                    "workloads": {"scanner": "background"},
                },
            },
            "sha256": "a" * 64,
        },
        "",
    )
    declared = win.findChild(QObject, "declaredWork")
    assert declared.property("visible") and not read.property("visible")
    assert "service ordinary · scanner background" in declared.property("text")
    assert "accepted by the NAS" in declared.property("text")
    assert "has not been verified" in declared.property("text")
    win.setProperty("en", False)
    assert "servizio ordinario · scanner in background" in declared.property("text")
    assert "Effetto sui processi non verificato" in declared.property("text")
    assert "Verificato." in win.property("status")
    shot("declared-work")
    bridge.finished.emit(
        "resident",
        {
            "app": {
                "id": "new-service",
                "profile": "new-profile-v1",
                "name": "New",
                "version": "1",
                "abi": "arm",
                "declared_work": {
                    "default": "ordinary",
                    "workloads": {"preview": "ordinary", "index": "background"},
                },
            },
            "sha256": "c" * 64,
        },
        "",
    )
    assert "index in background · preview ordinario" in declared.property("text")
    win.setProperty("en", True)
    assert "index background · preview ordinary" in declared.property("text")
    win.setProperty("en", False)
    win.setProperty("demo", True)
    win.setProperty("demo", False)
    assert not declared.property("visible")
    bridge.finished.emit(
        "resident",
        {"app": {"name": "Legacy", "version": "1", "abi": "arm"}, "sha256": "b" * 64},
        "",
    )
    assert "eredita la priorità" in declared.property("text")
    assert "scanner" not in declared.property("text")
    win.setProperty("device", {})
    win.go(5)
    easy = win.findChild(QObject, "quickWizard")
    for i in (1, 2):
        easy.setProperty("step", i)
        shot("quick" + str(i))
    easy.setProperty("advanced", True)
    shot("advanced")
    setup = win.findChild(QObject, "editor")
    setup.open()
    shot("editor")
    setup.close()
    win.go(2)
    win.syncCatalog(False)
    wait()
    assert win.property("failed")
    shot("error")
    win.setProperty("demo", True)
    win.setProperty("preview", True)
    win.syncCatalog(True)
    wait()
    assert not win.property("failed"), win.property("status")
    shot("catalog")
    win.go(1)
    win.inspectPlan("install")
    wait()
    assert bridge.history()[0]["state"] == "BLOCKED"
    shot("wizard")
    report = QUrl.fromLocalFile(str(tmp_path / "report.json"))
    assert bridge.exportReport(report, bridge.diagnostics())
    assert not bridge.exportReport(report, bridge.diagnostics())
    win.close()
    bridge.pool.shutdown()
