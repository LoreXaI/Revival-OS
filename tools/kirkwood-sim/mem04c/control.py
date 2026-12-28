# SPDX-License-Identifier: GPL-3.0-or-later
"""Discriminate virtual read path from the consumer, full comparison preserved."""

import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

from . import HERE, E


def source(shift=False):
    if shift:
        code = (HERE / "guest.c").read_bytes()
        return code.replace(
            b"static unsigned char buf[M], pattern[M];",
            b"static unsigned char buffers[2*M+4096] __attribute__((aligned(4096)));\n"
            b"static unsigned char *buf=buffers, *pattern=buffers+M+4096;",
        ).replace(b"memset(buf,123,sizeof(buf));", b"memset(buf,123,M);")
    return subprocess.run(
        [
            "patch",
            "--silent",
            "-o",
            "-",
            str(HERE / "guest.c"),
            str(HERE / "control.patch"),
        ],
        check=True,
        capture_output=True,
    ).stdout


def acquire(lab, work, shift):
    work.mkdir(parents=True, mode=0o700)
    folder = work / "tools/kirkwood-sim/mem04c"
    folder.mkdir(parents=True)
    (folder.parent / "mem04").symlink_to(HERE.parent / "mem04")
    (work / "wiki").symlink_to(E.parents[2])
    for name in ["PLAN.md", "acquire.py"]:
        shutil.copyfile(HERE / name, folder / name)
    (folder / "guest.c").write_bytes(source(shift))
    spec = importlib.util.spec_from_file_location(
        "reader_control", folder / "acquire.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.acquire(
        lab, work / ("arm3" if shift else "arm2"), [96, 192, 144] if shift else [144]
    )


if __name__ == "__main__":
    acquire(
        Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), "--shift" in sys.argv
    )
