#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package ordinary H3 GROW512 from two Kirkwood builds. Local regular files only."""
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

P1 = "67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa"
META = "f9694f157ba0a15164152d05964c102d47b6f013209d98db2b6b46bb6cd9197f"
DEP = "c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1"
LABEL = b"Revival 1.91 H3 GROW512"
PROFILE = "grow512-191"
MAC = "obj/drivers/net/ethernet/marvell/mv643xx_eth.o"
READ = "obj/mm/readahead.o"
SOURCES = {
    "src/include/linux/fs.h": "961818f1216936343ee675d9c4d6514828357bc71218dc832d805eaa5f0ebe40",
    "src/mm/readahead.c": "24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def",
    "src/mm/fadvise.c": "c7faa9480f0beb53566a127362ba4900e7bf77d40fd09da08eee0717ea027f01",
}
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
    label = LABEL
    hr = tools(a.repo)
    read, sha, need = (hr[key] for key in ("read", "digest", "require"))
    nor, kit = hr["NOR"], hr["KIT"]
    a.base = a.lab / "hr-softirq-01/a/base"
    a.stock = a.lab / "eth-06/a/napi96/kit/pair-forward"
    a.dtb = a.lab / "eth-06/a/napi96/dtb-a/H3-01B.dtb"
    a.p1 = a.lab / "smart-final-01/a/rc2/release/candidate.ext4"
    meta = json.loads(read(a.p1.parent / "p1.json", META))
    need(meta["version"] == "1.91-rc2" and meta["p1"] == P1, "RC2")
    need(not any(a.output.resolve().is_relative_to(p.resolve())
                 for p in (a.base, a.first, a.second, a.stock, a.p1.parent)), "private output")
    patch = sha(read(a.repo / "kernel/grow512-191/grow512.patch"))

    def objects(build):
        # Exclude host tools and generated aggregates, keep loadable objects.
        root = build / "obj"
        return {str(p.relative_to(root)): sha(read(p)) for p in root.rglob("*.o")
                if p.relative_to(root).parts[0] != "scripts" and
                p.name not in {"piggy.o", "vmlinux.o"} and
                not p.name.startswith(".tmp_vmlinux")}

    base = objects(a.base)

    def check_build(build, forward):
        if not forward:
            return hr["check_build"](build, False)
        read(build / "obj/.config", hr["CONFIG"])
        read(build / "obj/Module.symvers", hr["SYMVERS"])
        need(read(build / "obj/include/config/kernel.release") == (hr["REL"] + "\n").encode(), "UTS")
        need(read(build / "patch.sha256").decode().split()[0] == patch, "patch")
        current = objects(build)
        need(current.keys() == base.keys(), "kernel object set")
        changed = sorted(name for name, pin in current.items() if pin != base[name])
        need(changed == ["mm/fadvise.o", "mm/readahead.o"], str(changed))
        extra = (READ, "obj/mm/fadvise.o", *SOURCES)
        artifacts = {p: sha(read(build / p)) for p in (*hr["BASE"], *FIXED, *extra)}
        for path, ref in hr["BASE"].items():
            need((artifacts[path] == ref) == (path == MAC), path)
        for path, ref in (FIXED | SOURCES).items():
            need(artifacts[path] == ref, path)
        need(artifacts[READ] != sha(read(a.base / READ)), "unchanged RA object")
        need(hr["elf_note"](build / "obj/vmlinux", ".notes") == read(build / "notes"), "ELF notes")
        image_map = read(build / "obj/System.map").decode("ascii")
        names = {line.split()[-1].split(".")[0] for line in image_map.splitlines() if line}
        need("grow512" in names, "regular GROW512")
        disasm = subprocess.check_output(
            [os.environ["CROSS_COMPILE"] + "objdump", "-d", "--disassemble=page_cache_async_ra",
             build / READ], text=True)
        need(re.search(r"<grow512>.*mov\s+r2, #32.*mov\s+r1, #128\b.*<do_page_cache_ra>",
                       disasm, re.S), "async RA call to grow512 and 128/32 page request")
        need(not ({"v3_ra_open", "v3_ra_write", "v3_ra_read", "v3_ra_close", "v3_select",
                   "hr_diag_control", "v3_claim", "v3_release", "read_region_kb"} & names),
             "unexpected diagnostic")
        elf = read(build / "obj/vmlinux")
        for marker in (b"revival_ra", b"revival_v3", b"revival_hr", b"revival_rx2r"):
            need(marker not in elf, "diagnostic trace " + repr(marker))
        for path in (*extra, *FIXED):
            need(not (a.first / path).samefile(a.second / path), "distinct replicas")
        return artifacts, hr["check_modules"](build)

    def image(build, dtb, forward):
        original, info = hr["make_image"](build, dtb, forward)
        if not forward:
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
    result.update(profile=PROFILE, label=label.decode(), p1_manifest=META,
                  p1_modules_dep=DEP, usb_write=False, rootfs_identical=True,
                  prefix_fill="ff", prefix_00=zero, device_authorized=False,
                  patch_sha256=patch, compared_objects=len(base),
                  changed_objects=sorted(k for k, v in objects(a.first).items() if v != base[k]))
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    (a.output / "manifest.json").write_bytes(encoded)
    return sha(encoded)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = ArgumentParser(description=__doc__)
    for key in ("repo", "lab", "first", "second", "output"):
        cli.add_argument(key, type=Path)
    with redirect_stdout(sys.stderr):
        stamp = package(cli.parse_args())
    print(stamp)
