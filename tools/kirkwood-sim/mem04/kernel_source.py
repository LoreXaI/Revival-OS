# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore only the source subset needed by QK-01. No shared tree is writable."""

import gzip
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def check(ok, label):
    if not ok:
        raise ValueError(label)


def restore(root, dest, registry):
    archive = root / "out/kernel-sources/linux-6.12.119.tar.xz"
    check(
        digest(archive)
        == "143b287965acb9e270095b95894e59e2eba306d7e1f6b260d4ba74fca70c0333",
        "archive",
    )
    with gzip.open(registry / "base.json.gz") as source:
        base = json.load(source)
    with gzip.open(registry / "indexes.json.gz") as source:
        idx = json.load(source)[0]
    full = base | idx["changes"]
    check(
        not idx["removed"]
        and hashlib.sha256(json.dumps(full, sort_keys=True).encode()).hexdigest()
        == "d5c1b014910a90367ca8860c9e1e81463355fe7eeca73b18db7511f75fb966d7",
        "r4",
    )

    def include(k):
        if k.startswith(
            (
                "arch/um/scripts/",
                "arch/x86/entry/syscalls/",
                "tools/include/",
                "sound/ac97_bus.c",
                "sound/arm/",
                "sound/core/",
                "sound/pci/ac97/",
                "sound/sound_core.c",
            )
        ) or Path(k).name.startswith("Kconfig"):
            return True
        if k.startswith(("drivers/", "sound/")):
            if Path(k).name.startswith(("Kconfig", "Makefile", "Kbuild")):
                return True
            return not k.startswith(
                (
                    "drivers/gpu/",
                    "drivers/accel/",
                    "drivers/net/wireless/",
                    "drivers/media/",
                    "drivers/infiniband/",
                    "sound/",
                    "drivers/net/ethernet/",
                    "drivers/staging/",
                )
            ) or k.startswith(
                ("drivers/net/ethernet/realtek/", "drivers/net/ethernet/smsc/")
            )
        if k.startswith("arch/"):
            return k.startswith("arch/arm/") or k.count("/") == 1
        return not k.startswith(("Documentation/", "tools/", "samples/")) or Path(
            k
        ).name.startswith(("Kconfig", "Makefile", "Kbuild"))

    files = [k for k, v in full.items() if v[0] == "f" and include(k)]
    cost = sum(((full[k][3] + 4095) // 4096) * 4096 for k in files)
    print("source files, allocated bytes", len(files), cost, flush=True)
    check(cost < 850 * 2**20, "size")
    dest.mkdir(mode=0o700)
    names = "".join("linux-6.12.119/" + k + "\n" for k in files if k in base)
    subprocess.run(
        [
            "tar",
            "-xJf",
            archive,
            "--strip-components=1",
            "--no-same-permissions",
            "-C",
            dest,
            "-T",
            "-",
        ],
        input=names.encode(),
        check=True,
    )
    for k in files:
        p = dest / k
        if k in idx["changes"] and (k not in base or base[k][-1] != full[k][-1]):
            shutil.copyfile(registry / "delta" / full[k][-1], p)
        check(digest(p) == full[k][-1], k)


if __name__ == "__main__":
    restore(*map(Path, sys.argv[1:]))
