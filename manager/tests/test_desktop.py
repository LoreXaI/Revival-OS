import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("QT_QUICK_BACKEND", "software")
from pathlib import Path
from PySide6.QtCore import Qt, QObject, QUrl
from PySide6.QtGui import QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtQuickControls2 import QQuickStyle
from revival_manager import catalog
from revival_manager.desktop import Bridge, load
from revival_manager.core import Journal


def test_desktop(tmp_path, monkeypatch):
    monkeypatch.setattr(catalog, "_PROJECT_ROOT", None)
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication.instance() or QGuiApplication([])
    bridge = Bridge(Journal(tmp_path))
    engine = load(bridge)
    win = engine.rootObjects()[0]
    win.resize(1280,860)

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
    win.setProperty("device", {"model":"Other","matched":False})
    assert not evidence.property("visible")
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
