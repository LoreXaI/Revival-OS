"""Run from manager/ with the dev dependencies installed."""

import subprocess, sys, shutil
from pathlib import Path
from importlib.metadata import distributions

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
        "tools/launch.py",
    ],
    check=True,
)
root = Path("dist/revival-manager")
shutil.copyfile("../LICENSE", root / "LICENSE")
shutil.copyfile("docs/kit-example.json", root / "kit-example.json")
for d in distributions():
    for path in d.files or ():
        if ".dist-info/" in str(path) and any(
            word in str(path).lower() for word in ("license", "copying", "notice")
        ):
            dst = root / "notices" / str(path)
            dst.parent.mkdir(exist_ok=True, parents=True)
            shutil.copyfile(d.locate_file(path), dst)
