"""Verify the sealed r4 lab inputs before launching any guest."""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
LAB = {
    "root": "r4-root-md/candidate.ext4",
    "root_md": "r4-root-md/arm926.ext4",
    "kernel": "r4-root-md/kernel/arch/arm/boot/zImage",
    "kconfig": "r4-root-md/kernel/.config",
    "dtc": "r4-root-md/kernel/scripts/dtc/dtc",
    "dtb": "legacy-compat/out/phase5-services-qemu/versatile-pb.dtb",
    "qemu": "legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm",
    "system_arm": "legacy-compat/out/full-system-test-tools/extract/usr/bin/qemu-system-arm",
    "qemu_data": "legacy-compat/out/full-system-test-tools/extract/usr/share/qemu",
    "smbclient": "smb-physical-size.DGoNy68D/client/usr/bin/smbclient",
}
RUNNERS = ["buildroot/full-system/test-release-qemu.py",
           "buildroot/full-system/storage-layout/test-raid-personalities-qemu.py",
           "buildroot/full-system/test-raid-startup-qemu.py",
           "buildroot/full-system/storage-maintenance/test-md-load-qemu.py",
           "buildroot/full-system/test-data-write-services-qemu.py",
           "buildroot/phase5/test-services-qemu.py"]


def sha(path):
    if not path.is_file():
        raise ValueError(f"regular file required: {path.name}")
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def inspect(base):
    paths = {k: (base / v).resolve(strict=True) for k,v in LAB.items()}
    digests = {k: sha(p) for k,p in paths.items() if k != "qemu_data"}
    if not paths["qemu_data"].is_dir():
        raise ValueError("QEMU data")
    return paths, {"paths": LAB, "sha256": digests,
                   "runner_sha256": {p: sha(HERE.parents[2] / p) for p in RUNNERS}}


def check(base):
    paths, data = inspect(base)
    if data != json.loads((HERE / "inputs.json").read_text()):
        raise ValueError("lab input or runner drift")
    return paths, data


def inventory(paths):
    def output(*args):
        p = subprocess.run(args, timeout=10, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        # QEMU can exit 1 after listing the available netdev backends.
        if p.returncode and not (args[1:] == ("-netdev","help") and p.returncode == 1
                                 and "user" in p.stdout.split()):
            p.check_returncode()
        return p.stdout
    q = paths["qemu"]
    checks = {}
    for arg, key in [("-machine", "versatilepb"), ("-cpu", "arm926"),
                     ("-device", "rtl8139"), ("-netdev", "user")]:
        checks[key] = key in output(q, arg, "help")
    checks["icount"] = "-icount" in output(q, "-help")
    if not all(checks.values()):
        raise ValueError(checks)
    return dict(qemu=output(q, "--version").splitlines()[0],
                smbclient=output(paths["smbclient"], "--version").strip(),
                dtc=output(paths["dtc"], "--version").strip(),
                host_python=sys.version.split()[0], features=checks,
                libs={k:version(k) for k in ("pexpect", "smbprotocol", "pyspnego")})


if __name__ == "__main__":
    paths, summary = inspect(Path(sys.argv[1]))
    print(json.dumps(summary, indent=2))
    print(json.dumps(inventory(paths), indent=2), file=sys.stderr)
