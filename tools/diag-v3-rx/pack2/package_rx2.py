#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package the independently built RX2 kernel, matching RootFS1 and BBL-based p1.
This offline tool does not sign, install, mount or load anything.
"""
import argparse
from contextlib import redirect_stdout
import json
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

import bbl
from bbl import EXT, NF, RP, rx1, p1, need, read, digest
import rootfs

PROFILE = "v3-rx2-bbl"
LABEL = b"Revival 1.91 DIAG v3-RX2-BBL"
HOOKS = {NF:{"shmem_rx_register","shmem_rx_withdraw"}, RP:{"revival_rx_vector"},
         EXT:{"rxext_get_folio"}}
EXPORTS = sorted(set.union(*HOOKS.values()))
DRIVERS = (rx1.MAC,"obj/mm/shmem.o","obj/mm/filemap.o")
MD = ("drivers/md/md-mod.ko","drivers/md/raid1.ko")
KERNEL = "revival-direct.uImage"
RAM = "RootFS1-stock.bin"
PRIVATE = "0638265380fbeca6c3033bbe221c5fa6a56cfc81cd3e0830677dada41e4c0f87"
PUBLIC = "fe6bd85972311d914a9ec7429f3709d2e476ac3d2b6928eedade1e4d45fe6db7"


def abi(stock, current):
    delta = [f"0x00000000\t{k}\tvmlinux\tEXPORT_SYMBOL_GPL\t" for k in EXPORTS]
    lines = current.decode().splitlines()
    need(sorted(lines) == sorted(stock.decode().splitlines() + delta), "export delta")
    return {row.split()[1]:row.split()[2] for row in lines}


def modules_check(old, new, pins):
    need(len(old)==50 and set(pins)==set(HOOKS) and new=={**old,**pins} and
         all(old[k]!=new[k] for k in pins), "module delta")


def verify_build(v2, base, old, target, pins):
    cfg = read(target/"obj/.config", v2["CONFIG"])
    need(all(s in cfg.splitlines() for s in (b"CONFIG_MACH_KIRKWOOD=y",
         b"CONFIG_EXT4_FS=m",b"CONFIG_MV643XX_ETH=y",b"CONFIG_NFSD=m")), "H3 target")
    need(read(target/"obj/include/config/kernel.release") == (p1.REL+"\n").encode(), "UTS")
    symbols = abi(read(base/"obj/Module.symvers",v2["SYMVERS"]),read(target/"obj/Module.symvers",
                  pins["symvers"]))
    artifacts = {key:digest(read(target/key)) for key in [*v2["BASE"],*DRIVERS]}
    elf = target/"obj/vmlinux"
    need(artifacts == pins["artifacts"] and artifacts[rx1.MAC]!=v2["BASE"][rx1.MAC] and
         v2["elf_note"](elf,".notes")==read(target/"notes"), "kernel pins")
    names = {x[7] for x in rx1.symbols(elf) if x[6]!="UND"}
    for k in EXPORTS:
        need(k in names and "__ksymtab_"+k in names, "missing export "+k)
    need("hr_diag_control" not in names and "revival_cb_mode" in names and
         any(name.startswith("cb128_copy") for name in names), "CB128 gate")
    sections = sp.check_output(["readelf","-SW",elf],text=True)
    bss = re.findall(r"\[\s*(\d+)\]\s+\.bss\s+NOBITS",sections)
    need(len(bss)==1, "unique BSS")
    gate = {"rx_owned":"1","rx_profile":"4","rx_pin":"4","rx_active":"4","rx_port":"4",
            "cb_seen":"4","cb_eligible":"4","cb_copied":"4"}
    need(sorted((x[7],x[2]) for x in rx1.symbols(elf) if x[7] in gate and
                x[6]==bss[0] and x[3]=="OBJECT") == sorted(gate.items()), "RX2 BSS")
    need(b"revival_rx2\0" in read(elf), "gate identity")
    modules = v2["PAIR"]["modules"](target)
    modules_check(old,modules,pins["modules"])
    notes = {}
    for key in sorted(modules):
        path = target/"modules"/v2["LIB"]/"kernel"/key
        imports = {x[7] for x in rx1.symbols(path) if x[6]=="UND" and x[4]=="GLOBAL"}
        need(imports <= symbols.keys(), "unresolved "+key)
        need(imports.intersection(EXPORTS) == HOOKS.get(key,set()), "import "+key)
        if key not in HOOKS and key not in MD:
            continue
        mi = sp.check_output(["readelf","-p",".modinfo",path],text=True)
        need("vermagic="+p1.REL+" ARMv5 p2v8" in mi and "license=GPL" in mi,"metadata "+key)
        dependencies = set(mi.split("depends=")[1].splitlines()[0].split(",")) - {""}
        need(dependencies == {Path(symbols[s]).name for s in imports
                              if symbols[s]!="vmlinux"}, "providers "+key)
        need("parmtype=rx_align:" not in mi and "parmtype=rxpage:" not in mi,"old control")
        notes[Path(key).stem] = digest(v2["elf_note"](path,".note.gnu.build-id"))
    return artifacts,modules,notes


def image(v2, build, dtb):
    raw, details = v2["make_image"](build,dtb,True)
    nor = v2["NOR"]
    data, load, entry = nor["payload"](raw,2,0)
    need(load==entry==nor["Z_ENTRY"] and
         raw==nor["legacy"](data,2,0,load,b"Revival HR-SOFTIRQ-01 DIAG v2"),"source header")
    named = nor["legacy"](data,2,0,load,LABEL)
    need(nor["payload"](named,2,0)==(data,load,entry) and named[8:32]==raw[8:32] and
         named[64:]==raw[64:] and named[32:64].rstrip(b"\0")==LABEL,"renamed image")
    return named,dict(details,uImage=digest(named))


def stage(v2, directory, src, fixed, old, mods, kernel, back, dtb, ram_path, builds):
    pair, kit = v2["PAIR"], v2["KIT"]
    lib = Path("modules")/v2["LIB"]/"kernel"
    updates = {k:mods[k] for k in HOOKS}
    first, second = builds
    pdir = directory/"p1"
    pdir.mkdir(mode=0o700)
    before = pdir/"return.ext4"
    after = pdir/"forward.ext4"
    bbl.preserve(src,before,bbl.BBL)
    sp.run(["e2fsck","-fn",before],capture_output=True,check=True)
    prev = p1.catalogue(before,old,fixed,v2)
    result = bbl.create(before,after,first/lib,updates)
    check = directory/"check.ext4"
    need(result==bbl.create(before,check,second/lib,updates) and
         read(after)==read(check),"p1 repeatability")
    check.unlink()
    new = p1.catalogue(after,mods,fixed,v2)
    (pdir/"SHA256SUMS").write_text(f'{result["p1"]}  forward.ext4\n{bbl.BBL}  return.ext4\n')
    root = directory/"rx2.bin"
    other = directory/"check.bin"
    cpio = rootfs.create(v2,ram_path,root,old,mods,first/lib/EXT)
    need(cpio==rootfs.create(v2,ram_path,other,old,mods,second/lib/EXT) and
         read(root)==read(other),"RootFS1 repeatability")
    other.unlink()
    ram = read(root,cpio["rootfs"])
    root.unlink()
    stock = read(ram_path,v2["RAM"])
    # The historical transition() only verifies the two kernel prefixes
    # and the immutable H3 rescue image. Validate the new slot separately.
    prefixes = v2["transition"](kernel,back,stock,dtb)
    need(ram!=stock and rootfs.expand(ram)[1]==cpio["gzip_free_B"], "new slot")
    seals = {}
    for side,body,init,pin in zip(("forward","return"),(kernel,back),(ram,stock),prefixes,strict=True):
        seals[side] = pair["emit"](directory/side,body,init)
        k,r = kit["rescue_pair"](directory/side,rootfs.SLOT)
        need(digest(k)==pin and r==init, "pair "+side)
    need(seals["return"]==v2["RETURN"],"H3 exact return")
    return dict(p1=result["p1"], return_p1=bbl.BBL, p1_build=result,
                p1_details=new, return_p1_details=prev, p1_manifest=digest(read(pdir/"SHA256SUMS")),
                rootfs=cpio["rootfs"], return_rootfs=cpio["return_rootfs"], cpio=cpio,
                forward=seals["forward"], rollback=seals["return"],
                forward_prefix=prefixes[0], return_prefix=prefixes[1],
                forward_prefix_00=digest(kernel.ljust(kit["KERNEL_PREFIX"],b"\x00")))


def build(lab,work,output):
    v2 = rx1.tools()
    src, fixed = bbl.source(lab,v2)
    base = lab/"hr-softirq-01/a/base"
    stock = lab/"eth-06/a/napi96"
    previous = stock/"kit/pair-forward"
    builds = [work/"target",work/"replica"]
    need(not output.exists() and not output.is_symlink(),"new output only")
    for path in (base,stock,*builds,src.parent,rx1.ROOT,lab/"diag-v3-rx/c/kit",lab/"diag-v3-rx/c/bbl"):
        need(not output.resolve().is_relative_to(path.resolve()),"immutable input")
    dtb = read(stock/"dtb-a/H3-01B.dtb",v2["DTB"])
    read(previous/"SHA256SUMS",v2["RETURN"])
    v2["KIT"]["rescue_pair"](previous,rootfs.SLOT)
    old_image = read(previous/KERNEL,v2["IMAGE"])
    ram_path = previous/RAM
    _,old = v2["check_build"](base,False)
    rebuilt,baseline = v2["make_image"](base,dtb,False)
    need(rebuilt==old_image,"H3 rebuild")
    pins = json.loads(read(Path(__file__).with_name("pins.json"),
                           "4a6c2b7671ba194b98aae480ba5acdb670f447eb2c8abfb5cdec0193ce11c6f9"))
    a,b = [verify_build(v2,base,old,path,pins) for path in builds]
    need(a==b,"build identity")
    artifacts,mods,notes = a
    for key in [*artifacts,"obj/Module.symvers","obj/.config",
                *("modules/"+v2["LIB"]+"kernel/"+name for name in mods)]:
        need(not (builds[0]/key).samefile(builds[1]/key),"shared file "+key)
    named, details = image(v2,builds[0],dtb)
    need((named,details)==image(v2,builds[1],dtb),"identical kernels")
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        stage_info = stage(v2,directory,src,fixed,old,mods,named,old_image,dtb,ram_path,builds)
        report = dict(schema=4, profile=PROFILE, installed=False, signed_for_device=False,
                      physical_authorization=False, artifacts=artifacts, baseline=baseline,
                      module_notes=notes, changed_modules=pins["modules"],
                      modules_digest=v2["inventory"](mods), return_modules_digest=v2["MODULES"],
                      config=v2["CONFIG"], symvers=pins["symvers"], return_symvers=v2["SYMVERS"],
                      compared_modules=len(mods), exports=EXPORTS, dtb=v2["DTB"],
                      return_notes=v2["BASE"]["notes"], label=LABEL.decode(),
                      bbl_manifest=bbl.MANIFEST, **stage_info, **details)
        need(digest(rx1.encode(report)) == PRIVATE, "private release pin")
        (directory/"diag.json").write_bytes(rx1.encode(report))
        # Only final products are copied to the private deposit.
        output.mkdir(mode=0o700)
        for file in sorted(directory.rglob("*")):
            dst = output / file.relative_to(directory)
            if file.is_dir():
                dst.mkdir(mode=0o700)
            else:
                bbl.preserve(file,dst,digest(read(file)))
    return dict({k:v for k,v in report.items() if k not in
                 ("p1_details","return_p1_details","baseline","artifacts")},
                receipt=digest(read(output/"diag.json")),notes=artifacts["notes"],
                zImage=artifacts["obj/arch/arm/boot/zImage"],vmlinux=artifacts["obj/vmlinux"],
                mac=artifacts[rx1.MAC], builds=2,p1_replicas=2,rootfs_replicas=2,
                p1_catalogued=report["p1_details"]["catalogued"],checked_files=len(fixed),
                header_crc32=named[4:8].hex(), data_crc32=named[24:28].hex())


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C",TZ="UTC")
    cli=argparse.ArgumentParser(description=__doc__)
    for name in ("lab","work","output"):
        cli.add_argument(name,type=Path)
    with redirect_stdout(sys.stderr):
        result=build(**vars(cli.parse_args()))
    need(digest(rx1.encode(result)) == PUBLIC, "public release pin")
    sys.stdout.buffer.write(rx1.encode(result))
