"""Hosted CI smoke check. Exercise the installed files from an unrelated directory."""

import json
import os
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path


def check_package(root: Path, work: Path) -> None:
    version = tomllib.loads(Path("pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    assert (root / "VERSION").read_text(encoding="ascii") == version
    assert (root / "notices/Qt.txt").is_file()
    assert (root / "notices/LGPL-3.0.txt").is_file()
    for module in ("kit", "platform", "device", "secrets", "profiles"):
        sources = Path("src/revival_manager") / module
        for source in sources.glob("*.json" if module == "profiles" else "*.py"):
            frozen = root / "_internal/revival_manager" / module / source.name
            assert frozen.read_bytes() == source.read_bytes(), source

    exe = root / (
        "revival-manager.exe" if sys.platform == "win32" else "revival-manager"
    )
    anchor = subprocess.check_output(
        [exe, "--bootstrap-sha256"], cwd=work, text=True, timeout=60
    ).strip()
    assert anchor == "5bd6d6ae0a9aff9f43cd786394c0d67f9bb72469d07d26ee669640a8cde1b43e"
    print("Installed TUF bootstrap SHA-256", anchor)
    result = subprocess.run(
        [exe, "catalog", "--demo", "--preview", "--download"],
        cwd=work,
        check=True,
        stdout=subprocess.PIPE,
        timeout=60,
    )
    assert json.loads(result.stdout)["selected"]["channel"] == "preview"
    if sys.platform == "win32":
        # The offscreen plugin has no access to the Windows font database.
        os.environ["QT_QPA_PLATFORM"] = "windows"
        assert (root / "notices/Python.txt").is_file()
    subprocess.run([exe, "--smoke-gui"], cwd=work, check=True, timeout=60)
    data = (work / "desktop-smoke.png").read_bytes()
    assert data.startswith(b"\x89PNG\r\n\x1a\n") and len(data) > 10_000
    Path("dist/desktop-smoke.png").write_bytes(data)


def main() -> None:
    if os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError(
            "The install smoke test is for disposable hosted runners only"
        )
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        if sys.platform == "win32":
            root = work / "Revival Manager"
            flags = ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"]
            subprocess.run(
                [
                    Path("dist/RevivalManager-Setup.exe").resolve(),
                    *flags,
                    f"/DIR={root}",
                ],
                cwd=work,
                check=True,
                timeout=240,
            )
            try:
                check_package(root, work)
            finally:
                subprocess.run(
                    [root / "unins000.exe", *flags], cwd=work, check=True, timeout=120
                )
            assert not (root / "revival-manager.exe").exists()
        else:
            check_package(Path("dist/revival-manager").resolve(), work)


if __name__ == "__main__":
    main()
