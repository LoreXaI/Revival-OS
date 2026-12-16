import json, platform, sys
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Slot, Signal, QUrl
from PySide6.QtGui import QGuiApplication, QIcon, QDesktopServices
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuickControls2 import QQuickStyle
from .core import Journal, PROFILE
from .service import perform, error_code
from . import __version__

UI = Path(__file__).parent / "ui"


class Bridge(QObject):
    step = Signal(str)
    finished = Signal(str, "QVariant", str)

    def __init__(self, journal):
        super().__init__()
        self.journal = journal
        self.pool = ThreadPoolExecutor(1)
        self.active = False
        self.finished.connect(self.reset)

    @Slot()
    def reset(self):
        self.active = False

    @Slot(str, "QVariantMap")
    def run(self, op, params):
        if self.active:
            return
        self.active = True

        def task():
            try:
                result = perform(self.journal, op, params, self.step.emit)
                self.finished.emit(op, json.loads(json.dumps(result, default=str)), "")
            except Exception as e:
                code = error_code(e)
                self.finished.emit(op, {}, code)

        self.pool.submit(task)

    @Slot(str, "QVariant", result="QVariant")
    def read(self, key, default):
        return self.journal.get(key, default)

    @Slot(str, "QVariant")
    def save(self, key, value):
        self.journal.put(key, value)

    @Slot(result="QVariantList")
    def history(self):
        return self.journal.events()

    @Slot()
    def openDownload(self):
        path = self.journal.get("downloadFolder")
        if path and Path(path).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot()
    def openOutput(self):
        path = self.journal.get("lastFolder")
        if path and Path(path).is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    @Slot(QUrl, result=str)
    def local(self, url):
        return url.toLocalFile()

    @Slot(QUrl, str, result=bool)
    def exportReport(self, url, preview):
        try:
            if (
                not url.isLocalFile()
                or Path(url.toLocalFile()).suffix.lower() != ".json"
            ):
                return False
            if preview != self.diagnostics():
                return False
            with open(url.toLocalFile(), "x", encoding="utf8") as f:
                f.write(preview)
            return True
        except OSError:
            return False

    @Slot(result=str)
    def diagnostics(self):
        return json.dumps(
            dict(
                schema=1,
                manager=__version__,
                host=platform.system(),
                events=self.history(),
            ),
            indent=2,
        )


def local_folders():
    root = (
        Path(sys.executable).parent.parent
        if getattr(sys, "frozen", False)
        else UI.parents[2] / "dist"
    ) / "local-releases"
    return [str(p.parent) for p in root.glob("*/kit.json") if not p.is_symlink()]


def load(bridge):
    engine = QQmlApplicationEngine()
    ctx = engine.rootContext()
    for key, value in dict(
        api=bridge,
        profile=PROFILE,
        hostOS=platform.system(),
        homeFolder=str(Path.home()),
        localFolders=local_folders(),
        managerVersion=__version__,
    ).items():
        ctx.setContextProperty(key, value)
    engine.load(UI / "Main.qml")
    if not engine.rootObjects():
        raise RuntimeError("QML")
    return engine


def main(*, smoke=False):
    QQuickStyle.setStyle("Basic")
    app = QGuiApplication(sys.argv[:1])
    if smoke and sys.platform == "linux":
        from PySide6.QtGui import QFont, QFontDatabase

        # Use a known face on headless runners without a desktop font preference.
        font = Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")
        if font.is_file():
            fid = QFontDatabase.addApplicationFont(str(font))
            families = QFontDatabase.applicationFontFamilies(fid)
            if families:
                app.setFont(QFont(families[0]))
    app.setApplicationName("Revival OS Manager")
    app.setWindowIcon(QIcon(str(UI / "logo.svg")))
    bridge = Bridge(Journal())
    engine = load(bridge)
    if smoke:
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QFontMetrics

        def check_window(window=engine.rootObjects()[0]):
            frame = window.grabWindow()
            ok = window.isVisible() and frame.width() >= 1024 and frame.height() >= 700
            metrics = QFontMetrics(app.font())
            ok = ok and all(metrics.inFontUcs4(ord(c)) for c in "Revival OS àèìòù")
            print(
                "Qt",
                app.platformName(),
                frame.size(),
                metrics.fontDpi(),
                app.font().family(),
                "missing:",
                [c for c in "Revival OS àèìòù" if not metrics.inFontUcs4(ord(c))],
            )
            target = Path("desktop-smoke.png")
            app.exit(0 if ok and not target.exists() and frame.save(str(target)) else 1)

        QTimer.singleShot(800, check_window)
        QTimer.singleShot(15000, lambda: app.exit(1))
    result = app.exec()
    del engine
    return result
