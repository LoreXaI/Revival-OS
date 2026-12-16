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


def _supports_dts_string_lists(dtc: str) -> bool:
    """Check the DTB round trip required by the release's UART1 helper."""
    prop = b'compatible = "revival,host", "revival,test";'
    data = b"/dts-v1/; / { " + prop + b" };"
    try:
        for src, dst in (("dts", "dtb"), ("dtb", "dts")):
            data = subprocess.run(
                [dtc, "-q", "-I", src, "-O", dst, "-"],
                input=data,
                capture_output=True,
                check=True,
                timeout=5,
                env={"PATH": linux_path(), "LC_ALL": "C"},
            ).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return prop in data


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
            if tool == "dtc" and not _supports_dts_string_lists(path):
                blockers.append("KIT_DTC_STRING_LIST_REQUIRED")
            flag = FLAGS.get(tool, "--version")
            tools[tool] = (_version([path, flag]) if flag else "") or "present"
        version = re.match(r"Python (\d+)\.(\d+)", tools.get("python3", ""))
        if not version or tuple(map(int, version.groups())) < (3, 12):
            blockers.append("KIT_PYTHON_312_REQUIRED")
    elif backend == "wsl2":
        from .wsl import probe

        guest = probe(mode, required_bytes)
        blockers.extend(guest["blockers"])
        tools.update(guest["tools"])
        free = min(free, guest.get("free_bytes", free))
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
