#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a paired RX kernel and OPT03 p1 offline. No device I/O, signing or installation."""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import runpy
import subprocess as sp
import sys
import tempfile

import p1
from p1 import NF, RP, digest, need, read


ROOT = Path(__file__).resolve().parents[3]
NAME = b"Revival 1.91 DIAG v3-RX"
PROFILE = "v3-rx"
P1_RX = "c95d20dfbe0a3e7de27b939de1ac92c32725fbaff4c9efe676ddc1ac37395c5f"
SYMVERS = "979193a4bf34feb3e12be1c0af20f7ae49c62c9f7a17dbb1dc5dc3b5207a1042"
KIT_PIN = "a31364480e4c4f93dc1c14f4a245751ecb44f921dc2d77b8bd3b81d73ebbc070"
NOTES = "f3f7358b1c4199340ff1a28f315dedf6bfd6ebe97e46435d4e49fb6327d41e93"
VMLINUX = "079d2d1ef5a8256d9d6a68553db2b092e71a6f616123081b5e2df23c8f920966"
ZIMAGE = "b4bea20e17588d51f72632111b8cdb0f8f650a437fc407dd90a7bf01a0a954e0"
MAC = "obj/drivers/net/ethernet/marvell/mv643xx_eth.o"
HOOKS = {NF: {"shmem_rx_register", "shmem_rx_withdraw"}, RP: {"revival_rx_vector"}}
OPT_REPORT = "wiki/docs/testing/evidence/opt-03/composition-v1/composition.json"
OPT_PIN = "879fba6fe7b1d7803481a9dc9cbbae518e55b1c14a4c2a06c3d9bf986c31514c"
SCRIPTS = {
    "kernel/hr-softirq-01/package.py": "0b619d7e1d331a3c779b540e3769ae8bb5955d6c66e6d2861e980e1f012aff21",
    "kernel/candidate-191/pair.py": "d7fadea038f5cba89d8bd6a11d3ec83780625909886a24475269974a47400949",
    "kit/preflight-nor.py": "5f7c9ec36f4d8d6450d95b33085a23279cad748ed4d296e3f759562246060cbf",
    "recovery/nor-lab/simulate.py": "9355a8d1a683deda998bf8758d9eb43a80e946de0fa920b8a9fee8f6136b9b76",
    "recovery/phase4/check_ram_map.py": "90dadd6f960235643e2c62e0ec68cfa63c4d7b236b35927a70c9b06c6e5b18f6",
    "buildroot/full-system/direct-rootfs1/pack.py": "efcdc3ef82b63b8f7355852768885ed2dfe283381e915d5e2e15c2641ebc3537",
    "buildroot/full-system/usb-release-update.py": "d6e48b725c0fcb9bcb60a2a7be3f3d295bc2d7cfabdd1b6d6030d0e52fa651a6",
}


def tools():
    for path, pin in SCRIPTS.items():
        read(ROOT/path, pin)
    return runpy.run_path(str(ROOT/"kernel/hr-softirq-01/package.py"))


def encode(data):
    return (json.dumps(data, sort_keys=True, indent=2) + "\n").encode()


def symbols(elf):
    for line in sp.check_output(["readelf", "-Ws", elf], text=True).splitlines():
        x = line.split()
        if len(x) >= 8 and x[0].endswith(":"):
            yield x


def verify_symvers(control, trial):
    expected = {f"0x00000000\t{k}\tvmlinux\tEXPORT_SYMBOL_GPL\t"
                for k in HOOKS[NF] | HOOKS[RP]}
    old = control.decode().splitlines()
    current = trial.decode().splitlines()
    need(sorted(old + list(expected)) == sorted(current), "export delta")
    return {row.split()[1]: row.split()[2] for row in current}


def verify_modules(old, new):
    need(len(old) == 50 and new == {**old, **p1.PINS} and
         all(old[k] != new[k] for k in p1.PINS), "module delta")


def verify_build(v2, base, old, build):
    read(build/"obj/.config", v2["CONFIG"])
    need(read(build/"obj/include/config/kernel.release") == (p1.REL+"\n").encode(), "UTS")
    symbols_table = verify_symvers(read(base/"obj/Module.symvers", v2["SYMVERS"]),
                                   read(build/"obj/Module.symvers", SYMVERS))
    artifacts = {path:digest(read(build/path)) for path in v2["BASE"]}
    elf = build/"obj/vmlinux"
    need(artifacts["notes"] == NOTES and artifacts["obj/vmlinux"] == VMLINUX and
         artifacts[MAC] == v2["BASE"][MAC] and artifacts["obj/arch/arm/boot/zImage"] == ZIMAGE
         and v2["elf_note"](elf, ".notes") == read(build/"notes"), "kernel")
    names = {x[7] for x in symbols(elf) if x[6] != "UND"}
    for k in HOOKS[NF] | HOOKS[RP]:
        need(k in names and "__ksymtab_"+k in names, "export " + k)
    need(not {"rxext_get_folio","hr_diag_control"} & names, "foreign hook")
    # The kernel also has an unrelated rx_profile of 160 bytes in .data.
    sections = sp.check_output(["readelf", "-SW", elf], text=True)
    bss = re.findall(r"\[\s*(\d+)\]\s+\.bss\s+NOBITS", sections)
    need(len(bss) == 1, "unique BSS")
    gate = {"rx_owned":"1", "rx_profile":"4", "rx_pin":"4", "rx_active":"4"}
    need(sorted((x[7],x[2]) for x in symbols(elf) if x[7] in gate and
                x[6] == bss[0] and x[3] == "OBJECT") == sorted(gate.items()), "RX gate BSS")
    modules = v2["PAIR"]["modules"](build)
    verify_modules(old, modules)
    notes = {}
    for k in sorted(modules):
        path = build/"modules"/v2["LIB"]/"kernel"/k
        imports = {x[7] for x in symbols(path) if x[6]=="UND" and x[4]=="GLOBAL"}
        need(imports <= symbols_table.keys(), "unresolved " + k)
        need(imports & (HOOKS[NF] | HOOKS[RP]) == HOOKS.get(k,set()), "import " + k)
        if k not in p1.PINS and k not in ("drivers/md/md-mod.ko", v2["RAID1"]):
            continue
        mi = sp.check_output(["readelf","-p",".modinfo",path], text=True)
        need("vermagic="+p1.REL+" ARMv5 p2v8" in mi and "license=GPL" in mi, "metadata " + k)
        depends = set(mi.split("depends=")[1].splitlines()[0].split(",")) - {""}
        need(depends == {Path(symbols_table[s]).name for s in imports
                         if symbols_table[s]!="vmlinux"}, "providers " + k)
        need("parmtype=rx_align:" not in mi and "parmtype=rxpage:" not in mi, "old control")
        notes[Path(k).stem] = digest(v2["elf_note"](path, ".note.gnu.build-id"))
    return artifacts, modules, notes


def make_image(v2, build, dtb):
    image, details = v2["make_image"](build, dtb, True)
    nor = v2["NOR"]
    data, load, entry = nor["payload"](image, 2, 0)
    need(load == entry == nor["Z_ENTRY"] and
         image == nor["legacy"](data, 2, 0, load, b"Revival HR-SOFTIRQ-01 DIAG v2"), "source label")
    named = nor["legacy"](data, 2, 0, load, NAME)
    need(nor["payload"](named, 2, 0) == (data, load, entry) and
         named[8:32] == image[8:32] and named[64:] == image[64:] and
         named[32:64].rstrip(b"\0") == NAME, "label")
    return named, dict(details, uImage=digest(named))


def check_cpio(v2, archive, old, mods):
    # The stock image also contains the old NFS pair for rescue. Check all
    # original bytes first. Never substitute those modules after switch_root.
    report = v2["check_cpio"](archive, old)
    entries = {name:data for name, _, _, data in v2["PACK"]["archive_entries"](archive)}
    prefix = v2["LIB"]+"kernel/"
    catalogue = {k[len(prefix):]:digest(b) for k,b in entries.items() if k.endswith(".ko")}
    changes = {k:v for k,v in catalogue.items() if v != mods[k]}
    need(changes == {**v2["OLD_CPIO"], NF:old[NF], RP:old[RP]}, "rescue deltas")
    group = {line.split()[1].removeprefix("kernel/")
             for line in entries["etc/revival/modules/nfs"].decode().splitlines()}
    need(group == {NF, RP, "fs/lockd/lockd.ko", "fs/nfs_common/grace.ko"}, "rescue NFS")
    usb = entries["sbin/revival-usb-root"]
    need(usb.count(b"/sbin/revival-modules ") == 1 and
         usb.index(b"/sbin/revival-modules usb-root") < usb.index(b"switch_root") and
         b"revival-modules" not in entries["init"], "boot groups")
    need(all(catalogue[k] == mods[k] for k in report["usb_root"]) and
         not group.intersection(report["usb_root"]), "pre-switch delta")
    return dict(report, rescue_only_deltas=changes)


def build(lab, work, dst):
    v2 = tools()
    pair, kit = v2["PAIR"], v2["KIT"]
    base, first, second = lab/"hr-softirq-01/a/base", work/"target", work/"replica"
    stock = lab/"eth-06/a/napi96"
    previous = stock/"kit/pair-forward"
    src = lab/"opt-03/a/composition/combined/candidate.ext4"
    need(not dst.exists() and not dst.is_symlink(), "new output only")
    for path in (base, first, second, stock, src.parent, ROOT):
        need(not dst.resolve().is_relative_to(path.resolve()), "immutable input")
    dtb = read(stock/"dtb-a/H3-01B.dtb", v2["DTB"])
    read(previous/"SHA256SUMS", v2["RETURN"])
    kit["rescue_pair"](previous, 9 << 20)
    old_image = read(previous/pair["KERNEL"], v2["IMAGE"])
    ram = read(previous/pair["INIT"], v2["RAM"])
    _, old = v2["check_build"](base, False)
    rebuilt, baseline = v2["make_image"](base, dtb, False)
    need(old_image == rebuilt, "H3 rebuild")
    prod = json.loads(read(ROOT/OPT_REPORT, OPT_PIN))
    need(prod["p1"] == p1.OPT and prod["kernel"] == v2["BASE"]["notes"], "OPT03")
    fixed = prod["files"]
    need(digest(read(src)) == p1.OPT, "OPT03 image")
    old_info = p1.catalogue(src, old, fixed, v2)
    a = verify_build(v2, base, old, first)
    b = verify_build(v2, base, old, second)
    need(a == b, "two different builds")
    artifacts, mods, notes = a
    for path in [*v2["BASE"], "obj/Module.symvers", "obj/.config",
                 *("modules/"+v2["LIB"]+"kernel/"+name for name in mods)]:
        need(not (first/path).samefile(second/path), "shared build " + path)
    cpio = check_cpio(v2, previous/pair["INIT"], old, mods)
    image, details = make_image(v2, first, dtb)
    need((image, details) == make_image(v2, second, dtb), "kernel repeatability")
    prefixes = v2["transition"](image, old_image, ram, dtb)
    # Both files are regular copies. Never mutate a source or a USB volume.
    dst.mkdir(mode=0o700)
    folder = dst/"p1"
    folder.mkdir(mode=0o700)
    with (folder/"return.ext4").open("xb") as f:
        f.write(read(src, p1.OPT))
    need(read(folder/"return.ext4", p1.OPT) == read(src, p1.OPT), "OPT03 backup")
    sp.run(["e2fsck","-fn",folder/"return.ext4"], check=True, capture_output=True)
    lib = Path("modules")/v2["LIB"]/"kernel"
    imagefile = folder/"forward.ext4"
    target = p1.create(src, imagefile, first/lib)
    need(target["p1"] == P1_RX, "p1 RX")
    with tempfile.TemporaryDirectory(dir=work, prefix="p1-replica-") as tmp:
        other = Path(tmp)/"replica.ext4"
        need(target == p1.create(src, other, second/lib) and
             read(imagefile,P1_RX) == read(other,P1_RX), "p1 repeatability")
    fresh = p1.catalogue(imagefile, mods, fixed, v2)
    need(old_info["files"] == fresh["files"], "services")
    (folder/"SHA256SUMS").write_text(f"{P1_RX}  forward.ext4\n{p1.OPT}  return.ext4\n")
    receipts = {}
    for side, payload, pin in zip(("forward","return"),(image,old_image),prefixes,strict=True):
        receipts[side] = pair["emit"](dst/side, payload, ram)
        kernel, init = kit["rescue_pair"](dst/side, 9 << 20)
        need(digest(kernel) == pin and init == ram, side + " prefix")
    need(receipts["return"] == v2["RETURN"], "H3 return")
    report = dict(schema=3, profile=PROFILE, installed=False, signed_for_device=False,
                  physical_authorization=False, artifacts=artifacts, baseline=baseline,
                  module_notes=notes, changed_modules=p1.PINS, modules_digest=v2["inventory"](mods),
                  return_modules_digest=v2["MODULES"], compared_modules=len(mods),
                  config=v2["CONFIG"], symvers=SYMVERS, return_symvers=v2["SYMVERS"],
                  exports=sorted(HOOKS[NF]|HOOKS[RP]), cpio=cpio, dtb=v2["DTB"], rootfs=v2["RAM"],
                  p1=P1_RX, return_p1=p1.OPT, p1_build=target, p1_details=fresh,
                  return_p1_details=old_info, p1_manifest=digest(read(folder/"SHA256SUMS")),
                  forward=receipts["forward"], rollback=receipts["return"],
                  forward_prefix=prefixes[0], return_prefix=prefixes[1],
                  return_notes=v2["BASE"]["notes"], label=NAME.decode(), **details)
    need(digest(encode(report)) == KIT_PIN, "sealed pair")
    (dst/"diag.json").write_bytes(encode(report))
    return dict({k:v for k,v in report.items() if k not in
                 ("p1_details","return_p1_details","baseline","cpio","artifacts")},
                receipt=digest(read(dst/"diag.json")), notes=NOTES, zImage=ZIMAGE, vmlinux=VMLINUX,
                mac=artifacts[MAC], builds=2, p1_replicas=2, checked_files=len(fixed),
                pre_switch_modules=len(cpio["usb_root"]), cpio_modules=cpio["catalogued"],
                rescue_only_deltas=sorted(cpio["rescue_only_deltas"]),
                p1_catalogued=fresh["catalogued"], forward_prefix_00=digest(image.ljust(
                    kit["KERNEL_PREFIX"],b"\x00")), header_crc32=image[4:8].hex(),
                data_crc32=image[24:28].hex())


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C", TZ="UTC")
    cli = argparse.ArgumentParser(description=__doc__)
    for name in ("lab", "work", "dst"):
        cli.add_argument(name, type=Path)
    with redirect_stdout(sys.stderr):
        result = build(**vars(cli.parse_args()))
    sys.stdout.buffer.write(encode(result))
