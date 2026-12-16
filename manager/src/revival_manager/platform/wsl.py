"""Dedicated WSL 2 distribution. Host changes require a separate user action."""

import gzip
import hashlib
import os
import platform
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import httpx
from filelock import FileLock

DISTRO = "Revival-Manager"
USER = "revival"
BASE = "https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/ubuntu-base-24.04.5-base-amd64.tar.gz"
BASE_SHA256 = "e77b6f10c2590cef872b33ee9f635a0e3fd1f57fb074c0e52b5c7f56147a0c86"
PACKAGES = [
    "python3",
    "python3-cryptography",
    "python3-bcrypt",
    "ca-certificates",
    "openssl",
    "openssh-client",
    "dropbear-bin",
    "e2fsprogs",
    "fdisk",
    "util-linux",
    "binutils",
    "kmod",
    "cpio",
    "device-tree-compiler",
    "build-essential",
    "fakeroot",
    "curl",
    "wget",
    "git",
    "gzip",
    "xz-utils",
    "patch",
    "rsync",
    "file",
    "bc",
    "unzip",
    "bzip2",
    "flex",
    "bison",
    "libssl-dev",
    "libelf-dev",
    "libncurses-dev",
    "gawk",
    "perl",
    "locales",
    "tar",
    "diffutils",
    "findutils",
    "sed",
    "grep",
    "debianutils",
]
PATH = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"


def executable():
    return Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/wsl.exe"


def _root():
    return Path(os.environ["LOCALAPPDATA"]) / "RevivalManager" / "WSL"


def _command(*args, timeout=30):
    result = subprocess.run(
        [executable(), *args],
        check=False,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )

    if result.returncode:
        # Windows diagnostics can be localized and either UTF-8 or UTF-16LE.
        detail = (result.stdout + result.stderr).replace(b"\0", b"").upper()
        if any(
            marker in detail
            for marker in (
                b"HCS_E_HYPERV_NOT_INSTALLED",
                b"0X80370102",
                b"0X80370114",
            )
        ):
            raise ValueError("WSL_VIRTUALIZATION_UNAVAILABLE")
    return result


def _version():
    if not executable().is_file():
        raise ValueError("WSL_MISSING")
    result = _command("--list", "--verbose")
    if result.returncode:
        # A fresh WSL installation can have no registered distributions.
        if _command("--status").returncode:
            raise ValueError("WSL_UNAVAILABLE")
        return None
    content = result.stdout
    listing = content.decode("utf-16-le" if b"\0" in content else "utf-8", "replace")
    found = re.search(
        r"^\s*\*?\s*Revival-Manager\s+.+\s+([12])\s*$",
        listing,
        re.MULTILINE | re.IGNORECASE,
    )
    return int(found[1]) if found else None


def _owned():
    """Never adopt an unrelated distro solely because its display name matches."""
    if os.name != "nt":
        return False
    import winreg

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Lxss"
    ) as root:
        for index in range(winreg.QueryInfoKey(root)[0]):
            with winreg.OpenKey(root, winreg.EnumKey(root, index)) as distro:
                if (
                    winreg.QueryValueEx(distro, "DistributionName")[0].lower()
                    == DISTRO.lower()
                ):
                    folder = Path(winreg.QueryValueEx(distro, "BasePath")[0])
                    return (
                        folder.samefile(_root() / "system")
                        and (_root() / "imported").read_text() == BASE_SHA256
                    )
    return False


def guest_command(*args, user=USER):
    return [
        "--distribution",
        DISTRO,
        "--user",
        user,
        "--cd",
        "/",
        "--exec",
        "/usr/bin/env",
        "-i",
        f"PATH={PATH}",
        "LANG=C.UTF-8",
        f"HOME={'/root' if user == 'root' else '/home/revival'}",
        *args,
    ]


def require_managed():
    version = _version()
    if version is None:
        raise ValueError("WSL2_DISTRO_MISSING")
    if version != 2 or not _owned():
        raise ValueError("WSL2_UNQUALIFIED")


def probe(mode, minimum):
    try:
        require_managed()
        from .bridge import exchange

        return exchange("probe", {"mode": mode, "minimum": minimum}, {}, None)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        code = str(error)
        return {
            "blockers": [
                code if re.fullmatch("WSL[A-Z_0-9]+", code) else "WSL_UNAVAILABLE"
            ],
            "tools": {},
        }


def _download(destination: Path):
    checksum = hashlib.sha256()
    with (
        httpx.stream("GET", BASE, timeout=90) as response,
        destination.open("xb") as target,
    ):
        response.raise_for_status()
        for block in response.iter_bytes():
            if target.tell() + len(block) > 64 << 20:
                raise ValueError("WSL_IMAGE_SIZE")
            target.write(block)
            checksum.update(block)
    if checksum.hexdigest() != BASE_SHA256:
        raise ValueError("WSL_IMAGE_DIGEST")


def _bootstrap(*args):
    result = _command(*guest_command(*args, user="root"), timeout=1800)
    if result.returncode:
        raise ValueError("WSL_SETUP_FAILED")


def setup_wsl(action: str, *, consent: bool, progress=lambda step: None):
    if consent is not True:
        raise ValueError("WSL_CONSENT_REQUIRED")
    if platform.system() != "Windows" or platform.machine().lower() not in (
        "amd64",
        "x86_64",
    ):
        raise ValueError("WSL_WINDOWS_REQUIRED")
    if not executable().is_file():
        raise ValueError("WSL_MISSING")
    if action == "enable":
        progress("wsl-enable")
        if _command("--install", "--no-distribution", timeout=1800).returncode not in (
            0,
            3010,
        ):
            raise ValueError("WSL_ENABLE_FAILED")
        return {
            "state": "restart-required",
            "ready": False,
            "blockers": ["WSL_RESTART"],
            "backend": "wsl2",
        }
    if action != "setup":
        raise ValueError("WSL_ACTION")
    root = _root()
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    with FileLock(str(root / "setup.lock"), timeout=0):
        if _version() is None:
            if shutil.disk_usage(root).free < (4 << 30):
                raise ValueError("WSL_SPACE_INSUFFICIENT")
            folder = root / "system"
            if folder.exists() and any(folder.iterdir()):
                raise ValueError("WSL_FOLDER_OCCUPIED")
            with tempfile.TemporaryDirectory(dir=root) as tmp:
                progress("wsl-download")
                compressed = Path(tmp) / "ubuntu.tar.gz"
                image = Path(tmp) / "ubuntu.tar"
                _download(compressed)
                with gzip.open(compressed, "rb") as source, image.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
                progress("wsl-import")
                folder.mkdir(exist_ok=True)
                if _command(
                    "--import", DISTRO, folder, image, "--version", "2", timeout=600
                ).returncode:
                    raise ValueError("WSL_IMPORT_FAILED")
                (root / "imported").write_text(BASE_SHA256)
        require_managed()
        progress("wsl-packages")
        apt = ("DEBIAN_FRONTEND=noninteractive", "/usr/bin/apt-get")
        _bootstrap(*apt, "-o", "APT::Update::Error-Mode=any", "update")
        _bootstrap(*apt, "-y", "--no-install-recommends", "install", *PACKAGES)
        if _command(*guest_command("/usr/bin/id", "-u", USER, user="root")).returncode:
            _bootstrap("/usr/sbin/useradd", "-m", "-s", "/bin/bash", USER)
        from . import inspect_host

        status = inspect_host(root)
        status["state"] = "ready" if status["ready"] else "blocked"
        return status


def add_command(subparsers):
    wsl = subparsers.add_parser("wsl", help="Configura la distribuzione WSL 2 dedicata")
    wsl.add_argument("action", choices=("enable", "setup"))
    wsl.add_argument(
        "--consent", action="store_true", help="Autorizza installazione e download"
    )
    wsl.set_defaults(handler=lambda args: setup_wsl(args.action, consent=args.consent))
