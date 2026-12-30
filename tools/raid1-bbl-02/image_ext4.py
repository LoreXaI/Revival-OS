"""Read a pinned file from a local ext4 image through debugfs."""
import hashlib
import os
from pathlib import Path
import re
import subprocess


def read_checked(image: Path, internal_path: str, expected_sha256: str) -> bytes:
    """Return file bytes only when debugfs found the file and its digest matches."""
    if not image.is_file():
        raise ValueError("An ext4 image file is required")
    if not re.fullmatch(r"/[A-Za-z0-9._/-]+", internal_path):
        raise ValueError("A literal absolute ext4 path is required")
    if any(part in ("", ".", "..") for part in internal_path[1:].split("/")):
        raise ValueError("Use a canonical ext4 path")
    if not re.fullmatch(r"[a-f0-9]{64}", expected_sha256):
        raise ValueError("Expected SHA-256 must be lowercase hexadecimal")
    result = subprocess.run(
        ["debugfs", "-R", f"cat {internal_path}", os.fspath(image.absolute())],
        env={**os.environ, "LC_ALL": "C"},
        capture_output=True,
        timeout=15,
    )
    # debugfs can return zero while reporting that its input image or file is missing.
    messages = result.stderr.splitlines()
    if result.returncode or len(messages) != 1 or not re.fullmatch(rb"debugfs [0-9.]+ \([^\r\n]+\)", messages[0]):
        raise ValueError("debugfs could not read the ext4 file without diagnostics")
    data = result.stdout
    if not data:
        raise ValueError("The ext4 file is empty")
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError("The ext4 file digest does not match")
    return data
