#!/usr/bin/env python3
"""Stage MiniDLNA and its ARM shared-library closure for Revival's app manager."""

import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys


def main():
    output, payload = [Path(argument).resolve() for argument in sys.argv[1:]]
    target, sources = output / "target", output / "build"
    payload.mkdir()
    for folder in ("bin", "lib", "licenses"):
        (payload / folder).mkdir()
    companion = output / "host/bin"
    patchelf = os.environ.get("PATCHELF") or (companion / "patchelf")
    libraries = {
        "ld-linux.so.3", "libc.so.6", "libm.so.6", "libgcc_s.so.1",
        "libpthread.so.0", "libdl.so.2", "librt.so.1",
    }

    def stage(original, name):
        destination = payload / name
        shutil.copyfile(original, destination)
        destination.chmod(0o755)
        subprocess.run([companion / "arm-linux-strip", "--strip-unneeded", destination], check=True)
        inspect = [companion / "arm-linux-readelf", "-hAd", destination]
        elf = subprocess.check_output(inspect, text=True)
        if "(RPATH)" in elf or "(RUNPATH)" in elf:
            subprocess.run([patchelf, "--remove-rpath", destination], check=True)
            elf = subprocess.check_output(inspect, text=True)
        assert "ARM" in elf and "soft-float ABI" in elf and "Tag_CPU_arch: v5" in elf, name
        assert "(RPATH)" not in elf and "(RUNPATH)" not in elf, name
        for library in re.findall(r"\(NEEDED\).*?\[([^]]+)\]", elf):
            if library not in libraries:
                libraries.add(library)
                stage(target / "usr/lib" / library, "lib/" + library)

    stage(target / "usr/sbin/minidlnad", "bin/minidlnad")
    license_files = {
        "minidlna-1.3.3": ("COPYING", "LICENCE.miniupnpd"),
        "ffmpeg-6.1.5": ("LICENSE.md", "COPYING.LGPLv2.1"),
        "flac-1.4.3": ("COPYING.Xiph",),
        "libjpeg-9f": ("README",),
        "libid3tag-0.15.1b": ("COPYING", "COPYRIGHT"),
        "libexif-0.6.26": ("COPYING",),
        "libogg-1.3.5": ("COPYING",),
        "libvorbis-1.3.7": ("COPYING",),
        "libzlib-1.4": ("LICENSE",),
        "sqlite-3.50.4": ("tea/license.terms",),
    }
    for package, names in license_files.items():
        for name in names:
            shutil.copyfile(sources / package / name, payload / "licenses" / f"{package}-{Path(name).name}")

    lines = []
    for path in sorted(payload.glob("*/*")):
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{checksum}  {path.relative_to(payload)}\n")
    (payload.parent / "payload.sha256").write_text("".join(lines))


if __name__ == "__main__":
    main()
