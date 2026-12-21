#!/usr/bin/env python3
"""Compare the C and C++ acquisition gate with the production shell."""
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory

here = Path(__file__).resolve().parent
with TemporaryDirectory() as work:
    root = Path(work)
    readers = []
    for compiler, lang in (("cc", "c"), ("c++", "c++")):
        code = (here / "admission.h").read_text().replace("/run/revival-storage-protection", work)
        code += "\nint main(void) { return revival_acquisition_blocked() ? 1 : 0; }\n"
        exe = root / lang
        run([compiler, "-x", lang, "-Wall", "-Wextra", "-Werror", "-", "-o", exe],
            input=code, text=True, check=True)
        readers.append([exe])
    shim = (here / "storage-protection.sh").read_text().replace("/run/revival-storage-protection", work)
    readers.append(["busybox", "sh", "-c", shim + "\nstorage_guard || :; exit \"$protect_p2p\""])
    for marker in (None, "pending", "overflow"):
        if marker:
            (root / marker).touch()
        for reader in readers:
            assert run(reader, timeout=3).returncode == int(bool(marker))
        if marker:
            (root / marker).unlink()
print("PASS C, C++ and ash acquisition holds with no gate, pending and overflow")
