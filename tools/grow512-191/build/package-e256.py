#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package ordinary H3 E256-M16 from Kirkwood build and archived object, image and modules. Local regular files only."""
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
import zlib
from types import FunctionType

P1 = "67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa"
META = "f9694f157ba0a15164152d05964c102d47b6f013209d98db2b6b46bb6cd9197f"
DEP = "c7fbee1d60ef5740d316d4f10321fc4ef15a6dd1acfd7594d864799b74ff53b1"
LABEL = b"Revival 1.91 H3 E256-M16"
PROFILE = "grow-phy-01"
MAC = "obj/drivers/net/ethernet/marvell/mv643xx_eth.o"
READ = "obj/mm/readahead.o"
SOURCES = {
    "src/include/linux/fs.h": "961818f1216936343ee675d9c4d6514828357bc71218dc832d805eaa5f0ebe40",
    "src/mm/readahead.c": "bbdfa329a59a22837a0883a230870dbc50c900f33958b9ded2f003b8f7c1c269",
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
    a.base = a.lab / "grow512-191/build/target2"
    a.stock = a.lab / "grow512-191/build/kit/forward"
    a.dtb = a.lab / "eth-06/a/napi96/dtb-a/H3-01B.dtb"
    a.p1 = a.lab / "smart-final-01/a/rc2/release/candidate.ext4"
    meta = json.loads(read(a.p1.parent / "p1.json", META))
    need(meta["version"] == "1.91-rc2" and meta["p1"] == P1, "RC2")
    need(not any(a.output.resolve().is_relative_to(p.resolve())
                 for p in (a.base, a.first, a.second, a.stock, a.p1.parent)), "private output")
    history = json.loads(read(a.stock.parent / "manifest.json",
                              "53ed06b8b247f3efa6d2560e7b8ead2c6affec423b49f94a957e7d386d8dc6ed"))
    back = history["artifacts"]
    for path, ref in back.items():
        read(a.base / path, ref)
    base_patch = history["patch_sha256"]
    read(a.repo / "kernel/grow512-191/grow512.patch", base_patch)
    patch = sha(read(a.patch, "8613ab9758b9ad1a82442fd40146c19b71ecc2bf10493716c92e4bbd4ccf6d1c"))
    replica = {"E256.o": "956918f22dbca99b50f58882f4effaff40cf18008136ea8919f843cb2d88df27",
               "E256.zImage": "f03074dec7220a6fe8e605f8b54f8feda15289781773047c2752eaed00ce1400",
               "E256.modules": "63439781a9f6a1a173c1d9b070f33f2efeaaece8607de6214388892786446cf2"}
    for leaf, pin in replica.items():
        read(a.second / leaf, pin)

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
            return back, hr["check_modules"](build)
        read(build / "obj/.config", hr["CONFIG"])
        read(build / "obj/Module.symvers", hr["SYMVERS"])
        need(read(build / "obj/include/config/kernel.release") == (hr["REL"] + "\n").encode(), "UTS")
        need(read(build / "patch.sha256").decode().split()[0] == base_patch, "G512 patch")
        current = objects(build)
        need(current.keys() == base.keys() and len(base) == history["compared_objects"], "kernel object set")
        changed = sorted(name for name, pin in current.items() if pin != base[name])
        need(changed == ["mm/readahead.o"], str(changed))
        extra = (READ, "obj/mm/fadvise.o", *SOURCES)
        artifacts = {p: sha(read(build / p)) for p in (*hr["BASE"], *FIXED, *extra)}
        for path, ref in ((k, back[k]) for k in hr["BASE"]):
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
        need(re.search(r"<grow512>.*mov\s+r2, #64.*mov\s+r1, #128\b.*<do_page_cache_ra>",
                       disasm, re.S), "async RA call to grow512 and 128/64 page request")
        need(not ({"v3_ra_open", "v3_ra_write", "v3_ra_read", "v3_ra_close", "v3_select",
                   "hr_diag_control", "v3_claim", "v3_release", "read_region_kb", "align_mark"} & names),
             "unexpected diagnostic")
        elf = read(build / "obj/vmlinux")
        for marker in (b"revival_ra", b"revival_v3", b"revival_hr", b"revival_rx2r"):
            need(marker not in elf, "diagnostic trace " + repr(marker))
        for leaf, path in (("E256.o", READ), ("E256.zImage", str(hr["BOOT"] / "zImage"))):
            need(not (a.second / leaf).samefile(build / path) and artifacts[path] == replica[leaf], leaf)
        rows = read(a.second / "E256.modules").decode().splitlines()
        modules = hr["check_modules"](build)
        # C archived Kbuild output, before INSTALL_MOD_STRIP=1.
        raw = {line[68:]: line[:64] for line in rows}
        need(raw.keys() == modules.keys(), "archived module paths")
        for path, pin in raw.items():
            read(build / "obj" / path, pin)
            read(a.base / "obj" / path, pin)
        return artifacts, modules

    def image(build, dtb, forward):
        original, info = hr["make_image"](build, dtb, False)
        label = LABEL if forward else b"Revival 1.91 H3 GROW512"
        body, load, entry = nor["payload"](original, 2, 0)
        named = nor["legacy"](body, 2, 0, load, label)
        need(named[32:64].rstrip(b"\0") == label and nor["payload"](named, 2, 0) == (body, load, entry),
             "label, CRC, payload")
        return named, dict(info, uImage=sha(named))

    dep = subprocess.run(["debugfs", "-R", "cat /" + hr["LIB"] + "modules.dep", a.p1],
                         capture_output=True, check=True)
    need(len(dep.stderr.splitlines()) == 1 and sha(dep.stdout) == DEP, "p1 module dependencies")
    PAIR, KIT, LIB = hr["PAIR"], kit, hr["LIB"]
    require, digest, elf_note = need, sha, hr["elf_note"]
    DTB, RAM, CONFIG, SYMVERS, MODULES = (hr[k] for k in ("DTB", "RAM", "CONFIG", "SYMVERS", "MODULES"))
    IMAGE, RETURN, BASE = history["uImage"], history["forward"], back
    transition = specialize(hr["transition"], IMAGE=IMAGE)
    check_p1 = specialize(hr["check_p1"], P1=P1)
    check_cpio = hr["check_cpio"]
    old, ram_path = a.stock / PAIR["KERNEL"], a.stock / PAIR["INIT"]
    read(a.stock / "SHA256SUMS", RETURN)
    KIT["rescue_pair"](a.stock, 9 << 20)
    old_image, ram = read(old, IMAGE), read(ram_path, RAM)
    dtb = read(a.dtb, DTB)
    _, modules = check_build(a.base, False)
    rebuilt, previous = image(a.base, dtb, False)
    require(rebuilt == old_image, "qualified return rebuilt")
    p1 = check_p1(a.p1, modules)
    cpio = check_cpio(ram_path, modules)
    first, first_modules = check_build(a.first, True)
    require(first_modules == modules, "50 modules")
    new_image, target = image(a.first, dtb, True)
    prefix_hashes = transition(new_image, old_image, ram, dtb)
    md = a.base / "modules" / LIB / "kernel/drivers/md"
    notes = {name: digest(elf_note(md / (name + ".ko"), ".note.gnu.build-id"))
             for name in ("md-mod", "raid1")}
    stream = zlib.decompressobj(31)
    stream.decompress(ram)
    a.output.mkdir(mode=0o700)
    pair = {}
    for name, data, pin in zip(("forward", "return"), (new_image, old_image), prefix_hashes):
        path = a.output / name
        pair[name] = PAIR["emit"](path, data, ram)
        kernel, rootfs = KIT["rescue_pair"](path, 9 << 20)
        require(digest(kernel) == pin and rootfs == ram, name + " readback")
    require(pair["return"] == RETURN, "G512 pair")
    result = dict(schema=2, installed=False, signed_for_device=False, artifacts=first,
                baseline=previous, return_notes=BASE["notes"], module_notes=notes,
                config=CONFIG, symvers=SYMVERS, compared_modules=len(modules),
                modules_digest=hr["inventory"](modules), dtb=DTB, rootfs=RAM,
                rootfs_free_B=len(stream.unused_data), cpio=cpio, p1=P1, return_p1=P1,
                p1_details=p1, forward=pair["forward"], rollback=pair["return"],
                forward_prefix=prefix_hashes[0], return_prefix=prefix_hashes[1], **target)


    # QTS hardware procedure uses a different tail fill from the offline kit.
    # Expose both explicitly rather than silently accepting either at readback.
    zero = {}
    for direction in ("forward", "return"):
        data = read(a.output / direction / hr["PAIR"]["KERNEL"])
        zero[direction] = sha(data.ljust(kit["KERNEL_PREFIX"], b"\0"))
    need(zero["return"] == history["prefix_00"]["forward"], "QTS G512 return")
    result.update(profile=PROFILE, label=label.decode(), p1_manifest=META,
                  p1_modules_dep=DEP, usb_write=False, rootfs_identical=True,
                  prefix_fill="ff", prefix_00=zero, device_authorized=False,
                  patch_sha256=patch, base_patch_sha256=base_patch, archived_comparison=replica,
                  compared_objects=len(base),
                  changed_objects=["mm/readahead.o"])
    encoded = (json.dumps(result, indent=2, sort_keys=True) + "\n").encode()
    (a.output / "manifest.json").write_bytes(encoded)
    return sha(encoded)


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = ArgumentParser(description=__doc__)
    for key in ("repo", "lab", "first", "second", "output"):
        cli.add_argument(key, type=Path)
    cli.add_argument("--patch", type=Path)
    args = cli.parse_args()
    args.patch = args.patch or args.repo / "kernel/grow512-191/e256-m16.patch"
    with redirect_stdout(sys.stderr):
        stamp = package(args)
    print(stamp)
