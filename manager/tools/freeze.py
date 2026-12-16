"""Build the standalone desktop from manager/ with the dev dependencies."""

import shutil
import subprocess
import sys
import tomllib
from importlib.metadata import distributions, version
from pathlib import Path

from PySide6.QtCore import qVersion

project = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))["project"]
source = Path("src/revival_manager")
# These adapters are also copied into the isolated WSL environment as source.
adapters = [
    opt
    for module in ("kit", "platform", "secrets", "device")
    for opt in (
        "--add-data",
        f"{source.as_posix()}/{module}/*.py:revival_manager/{module}",
    )
]
subprocess.run(
    [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--exclude-module",
        "rfc3987_syntax",
        "--collect-submodules",
        "zeroconf",
        "--hidden-import",
        "bcrypt",
        "--onedir",
        "--name",
        "revival-manager",
        "--paths",
        "src",
        "--collect-data",
        "revival_manager",
        "--collect-data",
        "jsonschema_specifications",
        "--hidden-import",
        "PySide6.QtQuick",
        "--hidden-import",
        "PySide6.QtSvg",
        "--hidden-import",
        "PySide6.QtWidgets",
        *adapters,
        *(["--hide-console", "hide-early"] if sys.platform == "win32" else []),
        "tools/launch.py",
    ],
    check=True,
)
root = Path("dist/revival-manager")
shutil.copyfile("LICENSE", root / "LICENSE")
shutil.copyfile("docs/kit-example.json", root / "kit-example.json")
(root / "VERSION").write_text(project["version"], encoding="ascii")
notices = root / "notices"
notices.mkdir(exist_ok=True)
if sys.platform == "win32":
    shutil.copyfile(Path(sys.base_prefix) / "LICENSE.txt", notices / "Python.txt")
shutil.copyfile("tools/LGPL-3.0.txt", notices / "LGPL-3.0.txt")
for d in distributions():
    for path in d.files or ():
        if not path.parts[0].endswith(".dist-info"):
            continue
        if any(
            word in path.as_posix().lower()
            for word in ("license", "copying", "notice", ".spdx.json")
        ):
            dst = notices / path
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(d.locate_file(path), dst)
qt = qVersion()
binding = version("PySide6-Essentials")
(notices / "Qt.txt").write_text(
    f"""Revival OS Manager {project["version"]} uses dynamically loaded Qt {qt},
PySide6 Essentials {binding} and Shiboken {version("shiboken6")}.
Copyright The Qt Company Ltd and other contributors.
The Qt libraries and bindings are distributed under their applicable
open source licenses. See LGPL-3.0.txt, ../LICENSE and the wheel SPDX
inventories here. You may replace the shared libraries in _internal
with compatible modified versions and debug those modifications.

Upstream source archives
https://download.qt.io/archive/qt/{qt.rsplit(".", 1)[0]}/{qt}/single/
https://code.qt.io/cgit/pyside/pyside-setup.git/tree/?h=v{binding}
https://doc.qt.io/qt-6/licenses-used-in-qt.html
""",
    encoding="utf-8",
)
Path("dist/manager-version.iss").write_text(
    f'#define ManagerVersion "{project["version"]}"\n', encoding="ascii"
)
