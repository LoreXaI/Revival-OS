# SPDX-License-Identifier: GPL-3.0-or-later
"""QK ARM926 compile-time layout. Never call make, link, load or boot."""
import hashlib
import json
import shlex
import struct
import subprocess
import sys
from pathlib import Path

from .kernel_patch import ORIGINAL
from .kernel_source import check, digest

HERE = Path(__file__).parent.resolve()
PINS = {
    ".config": "da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019",
    "include/generated/autoconf.h": "7852bd8af341988ea826f67ceb358e3480b69874054a11fcded935939c1630c0",
    "net/core/skbuff.o": "de7924131b32f404176575fd574364be88a1f95e771367e3fe4fbd21287a42b8",
}
C_HASH = "3c9d9048d66ca045bb58221ecedce096650f7fe73d2a3197dd5dc655b27ebbaa"
CC_HASH = "ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00"
COPY_HASH = "0b7f70b745a1b3729a9ec95b2bd2de01727db5394ea9077beed07f95ddd74e58"
ARGS_HASH = "9d300957ddebce24d39af14256164501a6e7cf9db5c55067e57274df8d611744"
SECTION_HASH = "ed59108b6379a6a653fc606c1b31b413d5cba8561e95b57659e504c5c10c1e33"
OBJECT_HASH = "2b2b4b71e2ff5bdda9ea5fe3e9abf88cd2bf87fc8ae1abe06ef8f25d3fba7474"
FIELDS = (
    "pointer",
    "cache_line",
    "sk_buff",
    "skb_shared_info",
    "aligned_sk_buff",
    "aligned_shared_info",
    "max_tcp_header",
    "gro_max_head_pad",
    "tcp_head_align",
    "small_head_size",
    "small_head_cache_size",
    "truesize_zero",
    "end_offset",
    "initial_truesize",
    "tcp_truesize",
)


def inputs():
    return {
        **PINS,
        "gcc": CC_HASH,
        "objcopy": COPY_HASH,
        "skbuff.c": C_HASH,
        "kbuild_flags": ARGS_HASH,
        "probe": digest(HERE / "layout.c"),
    }


def sha(data):
    return hashlib.sha256(data).hexdigest()


def acquire(kernel, original, out):
    build = kernel / "build"
    linux = kernel / "linux"
    source = linux / "net/core/skbuff.c"
    check(digest(original / "arch/arm/boot/zImage") == ORIGINAL, "QK")
    check(digest(source) == C_HASH, "skbuff.c")
    for tree in (build, original):
        for name, pin in PINS.items():
            check(digest(tree / name) == pin, name)

    def saved(tree, src):
        path = tree / "net/core/.skbuff.o.cmd"
        line = path.read_text().splitlines(keepends=True)[0]
        cc, args = line.split(" := ", 1)[1].split(" ", 1)
        check(sha(args.replace(str(src), "LINUX").encode()) == ARGS_HASH, "Kbuild")
        return Path(cc), shlex.split(args)

    cc, args = saved(build, linux)
    ref_cc, _ = saved(original, original.parent / "lcd-lab/source")
    objcopy = cc.with_name("arm-linux-objcopy")
    check(cc == ref_cc and digest(cc) == CC_HASH, "compiler")
    check(digest(objcopy) == COPY_HASH, "objcopy")
    check(args[0] == "-Wp,-MMD,net/core/.skbuff.o.d", "dependency")
    check(args[-4:] == ["-c", "-o", "net/core/skbuff.o", str(source)], "argv")
    out.mkdir(mode=0o700)
    probe = HERE / "layout.c"
    commands = [
        [cc, *args[1:-4], "-c", "-o", out / "control.o", source],
        [cc, *args[1:-4], "-c", "-o", out / "layout.o", "-include", source, probe],
        [objcopy, "-O", "binary", "-j", ".mem04", out / "layout.o", out / "layout.bin"],
    ]
    with (out / "build.log").open("w") as log:
        for cmd in commands:
            print(shlex.join(map(str, cmd)), file=log, flush=True)
            subprocess.run(cmd, check=True, cwd=build, stdout=log, stderr=log)
    check(digest(out / "control.o") == PINS["net/core/skbuff.o"], "control")
    return {
        "qk": ORIGINAL,
        "inputs": inputs(),
        "control": digest(out / "control.o"),
        "object": digest(out / "layout.o"),
        "section": (out / "layout.bin").read_bytes().hex(),
        "binary": digest(out / "layout.bin"),
    }


def report(data):
    check(data["qk"] == ORIGINAL, "QK")
    check(data["control"] == PINS["net/core/skbuff.o"], "control")
    check(data["inputs"] == inputs(), "inputs")
    check(data["object"] == OBJECT_HASH, "object")
    raw = bytes.fromhex(data["section"])
    check(sha(raw) == data["binary"] == SECTION_HASH, "section")
    values = struct.unpack(f"<{len(FIELDS)}I", raw)
    return dict(zip(FIELDS, values, strict=True))


if __name__ == "__main__":
    kernel, original, out = (Path(arg).resolve() for arg in sys.argv[1:])
    data = acquire(kernel, original, out)
    (out / "layout.json").write_text(json.dumps(data, sort_keys=True) + "\n")
    print(report(data))
