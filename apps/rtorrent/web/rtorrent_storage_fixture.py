"""Synthetic storage admission for rTorrent ARM user-mode tests."""
from pathlib import Path
import time


def admission_fixture(root):
    """Keep admission and revalidation intact, with private paths and test ownership."""
    header = root / "admission.h"
    code = (Path(__file__).resolve().parents[3] / "buildroot/full-system/storage-protection/admission.h").read_text()
    code = code.replace("/run/revival-storage-protection", str(root / "storage"))
    header.write_text(code.replace(".st_uid==0", ".st_uid==geteuid()")
                          .replace(".st_gid==0", ".st_gid==getegid()"))
    return header


def publish_storage(root):
    directory = root / "storage"
    directory.mkdir(mode=0o700)
    gate = directory / "gate"
    proof = directory / "gate-proof"
    bits = f"{int(time.clock_gettime(time.CLOCK_BOOTTIME))} 0 0 0 0 0"
    gate.write_text(f"v1 {bits}\n")
    gate.chmod(0o644)
    proof.write_text(f"v1 1 {gate.stat().st_ino} {bits} 0 0 0 0 0\n")
    proof.chmod(0o644)
