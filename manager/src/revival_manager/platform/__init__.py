"""Non-mutating host inventory. The kit runs in an external Linux interpreter."""

import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

BASIC = "python3 sha256sum openssl ssh-keygen debugfs e2fsck tune2fs blkid sfdisk readelf modinfo cpio"
TOOLS = {
    "standard": BASIC + " cc dtc fdtget fdtput mkfs.ext4",
    "update": BASIC,
    "developer": BASIC
    + " fakeroot curl make gcc g++ git bash tar gzip xz patch rsync file bc unzip bzip2",
}
FLAGS = {
    "openssl": "version",
    "ssh-keygen": None,
    "debugfs": "-V",
    "e2fsck": "-V",
    "tune2fs": "-V",
    "mkfs.ext4": "-V",
    "dtc": "-v",
    "fdtget": "-V",
    "fdtput": "-V",
}


def linux_path() -> str:
    paths = [p for p in os.get_exec_path() if os.path.isabs(p)]
    return os.pathsep.join(
        dict.fromkeys(paths + ["/usr/sbin", "/usr/bin", "/sbin", "/bin"])
    )


def _version(command: list[str]) -> str:
    try:
        result = subprocess.run(
            command,
            check=False,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=5,
            env={"PATH": linux_path(), "LC_ALL": "C"},
        )
        output = result.stdout or result.stderr
        return output.decode(errors="replace").strip().split("\n")[0][:140]
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _wsl_blockers() -> list[str]:
    exe = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/wsl.exe"
    if not exe.is_file():
        return ["WSL_MISSING"]
    try:
        result = subprocess.run(
            [exe, "--list", "--verbose"], check=False, capture_output=True, timeout=10
        )
        if result.returncode:
            return ["WSL_UNAVAILABLE"]
        listing = result.stdout.decode(
            "utf-16-le" if b"\0" in result.stdout else "utf-8", "replace"
        )
        if not re.search(
            r"^\s*\*?\s*Revival-Manager\s+.+\s+2\s*$", listing, re.MULTILINE
        ):
            return ["WSL2_DISTRO_MISSING"]
        return ["WSL2_UNQUALIFIED"]
    except (OSError, subprocess.TimeoutExpired):
        return ["WSL_UNAVAILABLE"]


def inspect_host(
    workspace: Path, mode: str = "standard", required_bytes: int = 0
) -> dict:
    if mode not in TOOLS or required_bytes < 0:
        raise ValueError("Invalid host inspection request")
    folder = Path(workspace).resolve()
    while not folder.exists() and folder.parent != folder:
        folder = folder.parent
    free = shutil.disk_usage(folder).free
    backend = {"Linux": "linux", "Windows": "wsl2"}.get(
        platform.system(), "unsupported"
    )
    blockers, tools = [], {}
    if platform.machine().lower() not in ("x86_64", "amd64"):
        blockers.append("ARCH_UNSUPPORTED")
    if not folder.is_dir() or not os.access(folder, os.W_OK):
        blockers.append("WORKSPACE_UNAVAILABLE")
    if free < required_bytes:
        blockers.append("SPACE_INSUFFICIENT")
    if backend == "linux":
        if os.geteuid() == 0:
            blockers.append("ROOT_FORBIDDEN")
        if "microsoft" in platform.release().lower() and folder.is_relative_to("/mnt"):
            blockers.append("LINUX_FILESYSTEM_REQUIRED")
        for tool in TOOLS[mode].split():
            path = shutil.which(tool, path=linux_path())
            if not path:
                blockers.append("MISSING_" + tool)
                continue
            flag = FLAGS.get(tool, "--version")
            tools[tool] = (_version([path, flag]) if flag else "") or "present"
        version = re.match(r"Python (\d+)\.(\d+)", tools.get("python3", ""))
        if not version or tuple(map(int, version.groups())) < (3, 12):
            blockers.append("KIT_PYTHON_312_REQUIRED")
    elif backend == "wsl2":
        blockers.extend(_wsl_blockers())
    else:
        blockers.append("OS_UNSUPPORTED")
    return {
        "backend": backend,
        "ready": not blockers,
        "blockers": blockers,
        "tools": tools,
        "free_bytes": free,
        "required_bytes": required_bytes,
    }
