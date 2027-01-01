#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a private RAID1-READ-03B pair from two Kirkwood builds. Local regular files only."""
from argparse import ArgumentParser
from contextlib import redirect_stdout
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys
from types import FunctionType

P1 = "464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a"
META = "57705fb9cb666ac8685d0c02a26f2ca5d3d94c742a1c18d054b8edac48005414"
DEP = "c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1"
LABEL = b"Revival 1.91 DIAG READ-03B"
PROFILE = "raid1-read-03b"
SMALL_LABEL = b"Revival 1.91 DIAG READ-03B-C"
SMALL_PROFILE = "raid1-read-03b-compact"
SMALL_OBJECT = "c1d3d8be4a0cc7fbd464c051ca4d8cbcfd4e4d61b8f997c671c1836d2749f032"
NOTES03 = "745c83f61f0d7b9ed44e0d8d29f532850ae49fd51bc216502218357e4c1424b1"
MAC = "obj/drivers/net/ethernet/marvell/mv643xx_eth.o"
READ = "obj/mm/readahead.o"
FIXED = {
    "obj/mm/filemap.o": "e3f025c7eb69e20dcfafdc95ff53852f340ec89cb460c313666d2ba843c64d27",
    "obj/mm/shmem.o": "d89bc77cc44c7a7b62b99ae872409c704e6a0882648e2cace8f2d784b1918e36",
    "obj/drivers/md/raid1.o": "80bcf0622ca5aaed6ef6c07d79e04da8c43244ccc71f80335c53a179d0b62232",
    "obj/fs/nfsd/vfs.o": "29f30b59126456221027bccd241552c4c4d6f4fcd40b08fd9c74b1fb7c9075f3",
    "obj/net/sunrpc/svcsock.o": "4f3b8731fe136553353d78ef02ece8af9817ccc258d8927d4cf9613fafb58bb2",
    "obj/fs/ext4/inode.o": "623e7bcac212d74715f1558b6dff291964143b3a3f8ff874d9cc059571323ad1",
}
RECIPE = "kernel/hr-softirq-01/package.py"
TOOLS = {
    RECIPE: "0b619d7e1d331a3c779b540e3769ae8bb5955d6c66e6d2861e980e1f012aff21",
    "kernel/candidate-191/pair.py": "d7fadea038f5cba89d8bd6a11d3ec83780625909886a24475269974a47400949",
    "kit/preflight-nor.py": "5f7c9ec36f4d8d6450d95b33085a23279cad748ed4d296e3f759562246060cbf",
    "recovery/nor-lab/simulate.py": "9355a8d1a683deda998bf8758d9eb43a80e946de0fa920b8a9fee8f6136b9b76",
    "recovery/phase4/check_ram_map.py": "90dadd6f960235643e2c62e0ec68cfa63c4d7b236b35927a70c9b06c6e5b18f6",
    "buildroot/full-system/direct-rootfs1/pack.py": "efcdc3ef82b63b8f7355852768885ed2dfe283381e915d5e2e15c2641ebc3537",
    "buildroot/full-system/usb-release-update.py": "d6e48b725c0fcb9bcb60a2a7be3f3d295bc2d7cfabdd1b6d6030d0e52fa651a6",
}


def tools(repo):
    for name, pin in TOOLS.items():
        path = repo / name
        if not path.is_file() or path.is_symlink() or sha256(path.read_bytes()).hexdigest() != pin:
            raise ValueError(name)
    return runpy.run_path(str(repo / RECIPE))


def specialize(fn, **changes):
    # Private namespace for each call. Never alter the original recipe.
    return FunctionType(fn.__code__, dict(fn.__globals__, **changes))


def package(a):
    label = SMALL_LABEL if a.compact else LABEL
    hr = tools(a.repo)
    read, sha, need = (hr[key] for key in ("read", "digest", "require"))
    nor, kit = hr["NOR"], hr["KIT"]
    a.base = a.lab / "hr-softirq-01/a/base"
    a.stock = a.lab / "eth-06/a/napi96/kit/pair-forward"
    a.dtb = a.lab / "eth-06/a/napi96/dtb-a/H3-01B.dtb"
    a.p1 = a.lab / "smart-final-01/c/combined-8/candidate.ext4"
    meta = json.loads(read(a.p1.parent / "p1.json", META))
    need(meta["variant"] == "combined" and meta["p1"] == P1 and meta["h3"] == {
        "a/obj/vmlinux": hr["BASE"]["obj/vmlinux"],
        "dtb-a/H3-01B.dtb": hr["DTB"],
        "kit/pair-forward/RootFS1-stock.bin": hr["RAM"],
        "kit/pair-forward/revival-direct.uImage": hr["IMAGE"],
    }, "SMART-FINAL-01 combined-8 identity")
    need(not any(a.output.resolve().is_relative_to(p.resolve())
                 for p in (a.base, a.first, a.second, a.stock, a.p1.parent)), "private output")
    # Repeat the original H3, USB, CPIO, catalogue, boot window and return checks.
    # Only the diagnostic discriminator, image label and current p1 are different.
    generator = runpy.run_path(str(a.repo / "tools/raid1-read-03b/apply.py"))
    render, header = generator["render"], generator["header"]

    if a.compact:
        from compact import render

    def check_build(build, diag):
        if not diag:
            return hr["check_build"](build, False)
        read(build / "obj/.config", hr["CONFIG"])
        read(build / "obj/Module.symvers", hr["SYMVERS"])
        need(read(build / "obj/include/config/kernel.release") == (hr["REL"] + "\n").encode(), "UTS")
        raw = read(build / "original.c", "415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147")
        source = "src/mm/readahead.c"
        need(read(build / source) == render(raw.decode(), True).encode(), "RA source")
        head = "src/include/linux/fs.h"
        fs = read(build / "original.h", "67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5")
        generated = header(fs.decode()).encode()
        need(read(build / head) == generated and generated != fs, "RA file header")
        extra = (READ, source, head)
        artifacts = {p: sha(read(build / p)) for p in (*hr["BASE"], *FIXED, *extra)}
        for path, ref in hr["BASE"].items():
            need((artifacts[path] == ref) == (path == MAC), path)
        for path, ref in FIXED.items():
            need(artifacts[path] == ref, path)
        need(artifacts[READ] != sha(read(a.base / READ)), "unchanged RA object")
        need(artifacts["notes"] != NOTES03, "unmodified 03")
        if a.compact:
            need(artifacts[READ] == SMALL_OBJECT, "COMPACT object")
        need(hr["elf_note"](build / "obj/vmlinux", ".notes") == read(build / "notes"), "ELF notes")
        image_map = read(build / "obj/System.map").decode("ascii")
        names = {line.split()[-1].split(".")[0] for line in image_map.splitlines() if line}
        need({"v3_ra_open", "v3_ra_write", "v3_ra_read", "v3_ra_close", "v3_select", ("rr_step" if a.compact else "rr_decide")} <= names, "RA control")
        need(re.search(r"^[0-9a-f]+ [bB] v3_mode$", image_map, re.M), "RA starts disarmed")
        need(b"revival_ra\0" in read(build / READ), "RA endpoint")
        need(not ({"hr_diag_control", "v3_claim", "v3_release", "read_region_kb"} & names),
             "unexpected diagnostic")
        for path in (READ, *FIXED):
            need(not (a.first / path).samefile(a.second / path), "distinct replicas")
        return artifacts, hr["check_modules"](build)

    def image(build, dtb, diag):
        original, info = hr["make_image"](build, dtb, diag)
        if not diag:
            return original, info
        body, load, entry = nor["payload"](original, 2, 0)
        named = nor["legacy"](body, 2, 0, load, label)
        need(named[32:64].rstrip(b"\0") == label and nor["payload"](named, 2, 0) == (body, load, entry),
             "label, CRC, payload")
        return named, dict(info, uImage=sha(named))

    # build() compares both artifact sets and all 50 modules. Reconstructs and
    # verifies H3 independently. Both destinations are reread with rescue_pair().
    dep = subprocess.run(["debugfs", "-R", "cat /" + hr["LIB"] + "modules.dep", a.p1],
                         capture_output=True, check=True)
    need(len(dep.stderr.splitlines()) == 1 and sha(dep.stdout) == DEP, "p1 module dependencies")
    result = specialize(hr["build"], P1=P1, check_p1=specialize(hr["check_p1"], P1=P1),
                        check_build=check_build, make_image=image)(a)
    # QTS hardware procedure uses a different tail fill from the offline kit.
    # Expose both explicitly rather than silently accepting either at readback.
    zero = {}
    for direction in ("forward", "return"):
        data = read(a.output / direction / hr["PAIR"]["KERNEL"])
        zero[direction] = sha(data.ljust(kit["KERNEL_PREFIX"], b"\0"))
    result.update(profile=SMALL_PROFILE if a.compact else PROFILE, label=label.decode(), p1_manifest=META,
                  p1_modules_dep=DEP, usb_write=False, rootfs_identical=True,
                  prefix_fill="ff", prefix_00=zero, device_authorized=False,
                  endpoint="/proc/revival_ra", disarmed=True)
    if a.compact:
        result.update(compact_mode=8, modes=[0,1,3,4,8])
    else:
        result.update(native512_mode=5, bounded_mode=6)
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    (a.output / "diag.json").write_bytes(encoded)
    return sha(encoded)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--compact", action="store_true")
    for key in ("repo", "lab", "first", "second", "output"):
        cli.add_argument(key, type=Path)
    with redirect_stdout(sys.stderr):
        stamp = package(cli.parse_args())
    print(stamp)
