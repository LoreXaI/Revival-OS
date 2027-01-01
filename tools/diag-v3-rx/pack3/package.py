#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Package RX2 reduced, unchanged H3 RootFS1 and BBL-02-based p1.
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

import volume
from volume import EXT, NF, RP, bbl, rx1, p1, need, read, digest
import rootfs

PROFILE = "v3-rx2r-bbl02"
LABEL = b"Revival 1.91 DIAG v3-RX2R-BBL02"
UNIFIED = "v3-rxra512-bbl02"
UNIFIED_LABEL = b"Revival 1.91 DIAG v3-RXRA512"
UNIFIED_SOURCES = {
    "mm/readahead.c": "c5ad7000496173694e7fcc5733acd9ec800ad94b2dc63a71888c7f8f897e0308",
    "mm/shmem.c": "209036217b170a1212b2cfc8a24c0932487578e46af06bece62b732aa52a4f57",
}
REDUCED_SOURCES = {
    "mm/readahead.c": "415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147",
    "mm/shmem.c": "641aa7076ba6c599471a77f4b811e0c7f8b0404cde9a9859449c5ceca7b2d2f4",
}
RX_P1 = "ffc2a5b8af106fba87c2a8c783717bf0d2b7201e8de6ec0b500f6b6fbfc92744"
RX_MAC = "eebbb8d80aa6f98a6f4d57ecbd9bb486cb56fb95de71ebd134a950b32c3c5344"
HOOKS = rx1.HOOKS
EXPORTS = sorted(set.union(*HOOKS.values()))
DRIVERS = (rx1.MAC,"obj/mm/shmem.o","obj/mm/filemap.o")
MD = ("drivers/md/md-mod.ko","drivers/md/raid1.ko")
KERNEL = "revival-direct.uImage"
RAM = "RootFS1-stock.bin"


def layout(target, unified=False):
    """The added svc_sock field stays private to SUNRPC. Check all consumers."""
    src, obj = target/"src", target/"obj"
    h = "include/linux/sunrpc/svcsock.h"
    fields = read(src/h)
    need(fields.count(b"sk_rx_pad;") == 1, "svc_sock layout")
    pins = UNIFIED_SOURCES if unified else REDUCED_SOURCES
    for name,pin in pins.items():
        read(src/name, pin)
    if unified:
        need(read(volume.HERE.parent/"unified/grow.inc") in read(src/"mm/readahead.c"),
             "wrong growth implementation")
    else:
        gate = read(volume.HERE.parent/"reduced/gate.inc")
        need(gate in read(src/"mm/shmem.c") and not re.search(rb"\b25\b",gate), "wrong gate")
    headers = (h, "include/linux/revival_rxpage.h")
    files = ("mm/filemap.c", "mm/shmem.c", "fs/nfsd/vfs.c", "net/sunrpc/svcsock.c",
             "fs/ext4/inode.c", "drivers/net/ethernet/marvell/mv643xx_eth.c", *headers)
    if unified:
        files += ("mm/readahead.c",)
    sources = {k: read(src/k) for k in files}
    need(not any(b"rxext" in f for f in sources.values()), "foreign ext4 extension")
    need(not any(b"sk_rx_pad" in f for k,f in sources.items() if k not in
                 (h, "net/sunrpc/svcsock.c")), "non-private pad")
    # NFSD, shmem and filemap must see the same offer definition on ARM.
    for rel in ("fs/nfsd/.vfs.o.cmd", "mm/.shmem.o.cmd", "mm/.filemap.o.cmd"):
        need(headers[1].encode() in read(obj/rel), "shared offer header "+rel)
    users = []
    for group in ("fs/lockd", "fs/nfsd", "net/sunrpc"):
        for rel in (obj/group).rglob(".*.o.cmd"):
            if h.encode() in read(rel):
                users.append(str(rel.relative_to(obj)))
    need({"fs/lockd/.svc.o.cmd", "fs/nfsd/.nfssvc.o.cmd", "net/sunrpc/.svcsock.o.cmd"}
         <= set(users), "socket consumers")
    return dict(sources={k:digest(f) for k,f in sources.items()},
                svcsock_cmd=sorted(users), modversions=False, original_modules=48)


def abi(stock, current):
    delta = [f"0x00000000\t{k}\tvmlinux\tEXPORT_SYMBOL_GPL\t" for k in EXPORTS]
    lines = current.decode().splitlines()
    need(sorted(lines) == sorted(stock.decode().splitlines() + delta), "export delta")
    return {row.split()[1]:row.split()[2] for row in lines}


def modules_check(old, new, pins):
    need(len(old)==50 and set(pins)==set(HOOKS) and new=={**old,**pins} and
         all(old[k]!=new[k] for k in pins), "module delta")


def verify_build(v2, base, old, target, unified=False):
    cfg = read(target/"obj/.config", v2["CONFIG"])
    need(all(s in cfg.splitlines() for s in (b"CONFIG_MACH_KIRKWOOD=y",
         b"CONFIG_EXT4_FS=m", b"CONFIG_MV643XX_ETH=y", b"CONFIG_NFSD=m",
         b"CONFIG_SUNRPC=m", b"# CONFIG_MODVERSIONS is not set")), "H3 target")
    need(read(target/"obj/include/config/kernel.release") == (p1.REL+"\n").encode(), "UTS")
    symbols = abi(read(base/"obj/Module.symvers",v2["SYMVERS"]),read(target/"obj/Module.symvers"))
    artifacts = {key:digest(read(target/key)) for key in [*v2["BASE"],*DRIVERS]}
    if unified:
        artifacts["obj/mm/readahead.o"] = digest(read(target/"obj/mm/readahead.o"))
        need(artifacts[rx1.MAC] == RX_MAC, "MAC differs from RX2R")
    elf = target/"obj/vmlinux"
    need(artifacts[rx1.MAC] != v2["BASE"][rx1.MAC] and
         v2["elf_note"](elf,".notes")==read(target/"notes"), "kernel pins")
    names = {x[7] for x in rx1.symbols(elf) if x[6]!="UND"}
    for k in EXPORTS:
        need(k in names and "__ksymtab_"+k in names, "missing export "+k)
    need(not {"hr_diag_control", "rxext_get_folio"} & names and
         any(name.split(".")[0] == "v3_select" for name in names) == unified and
         "revival_cb_mode" in names and
         any(name.startswith("cb128_copy") for name in names), "CB128 gate")
    sections = sp.check_output(["readelf","-SW",elf],text=True)
    bss = re.findall(r"\[\s*(\d+)\]\s+\.bss\s+NOBITS",sections)
    need(len(bss)==1, "unique BSS")
    gate = {"rx_owned":"1","rx_profile":"4","rx_pin":"4","rx_active":"4","rx_port":"4",
            "cb_seen":"4","cb_eligible":"4","cb_copied":"4"}
    if unified:
        del gate["rx_owned"]
        gate.update(dict.fromkeys(("revival_rxra_owner", "v3_mode", "v3_pin", "v3_reader",
                                   "v3_active"), "4"))
        need("rx_owned" not in names and "v3_ra_register" in names and
             b"revival_ra\0" in read(elf), "shared owner or RA control")
    need(sorted((x[7],x[2]) for x in rx1.symbols(elf) if x[7] in gate and
                x[6]==bss[0] and x[3]=="OBJECT") == sorted(gate.items()), "RX2 BSS")
    need(b"revival_rx2r\0" in read(elf), "gate identity")
    modules = v2["PAIR"]["modules"](target)
    modules_check(old,modules,{k:modules[k] for k in HOOKS})
    notes = {}
    for key in sorted(modules):
        path = target/"modules"/v2["LIB"]/"kernel"/key
        imports = {x[7] for x in rx1.symbols(path) if x[6]=="UND" and x[4]=="GLOBAL"}
        need(imports <= symbols.keys(), "unresolved "+key)
        need(imports.intersection(EXPORTS) == HOOKS.get(key,set()), "import "+key)
        if key not in HOOKS and key not in MD and key != EXT:
            continue
        mi = sp.check_output(["readelf","-p",".modinfo",path],text=True)
        need("vermagic="+p1.REL+" ARMv5 p2v8" in mi and "license=GPL" in mi,"metadata "+key)
        dependencies = set(mi.split("depends=")[1].splitlines()[0].split(",")) - {""}
        need(dependencies == {Path(symbols[s]).name for s in imports
                              if symbols[s]!="vmlinux"}, "providers "+key)
        need("parmtype=rx_align:" not in mi and "parmtype=rxpage:" not in mi,"old control")
        notes[Path(key).stem] = digest(v2["elf_note"](path,".note.gnu.build-id"))
    return artifacts,modules,notes,layout(target,unified),digest(read(target/"obj/Module.symvers"))


def image(v2, build, dtb, label=LABEL):
    raw, details = v2["make_image"](build,dtb,True)
    nor = v2["NOR"]
    data, load, entry = nor["payload"](raw,2,0)
    need(load==entry==nor["Z_ENTRY"] and
         raw==nor["legacy"](data,2,0,load,b"Revival HR-SOFTIRQ-01 DIAG v2"),"source header")
    named = nor["legacy"](data,2,0,load,label)
    need(nor["payload"](named,2,0)==(data,load,entry) and named[8:32]==raw[8:32] and
         named[64:]==raw[64:] and named[32:64].rstrip(b"\0")==label,"renamed image")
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
    bbl.preserve(src,before,volume.BBL)
    sp.run(["e2fsck","-fn",before],capture_output=True,check=True)
    prev = p1.catalogue(before,old,fixed,v2)
    result = volume.create(before,after,first/lib,updates)
    check = directory/"check.ext4"
    need(result==volume.create(before,check,second/lib,updates) and
         read(after)==read(check),"p1 repeatability")
    check.unlink()
    new = p1.catalogue(after,mods,fixed,v2)
    (pdir/"SHA256SUMS").write_text(f'{result["p1"]}  forward.ext4\n{volume.BBL}  return.ext4\n')
    ram = read(ram_path,v2["RAM"])
    cpio = rx1.check_cpio(v2,ram_path,old,mods)
    need(EXT in cpio["usb_root"] and mods[EXT] == old[EXT], "stock ext4 required")
    cpio["gzip_free_B"] = rootfs.expand(ram)[1]
    prefixes = v2["transition"](kernel,back,ram,dtb)
    seals = {}
    for side,body,init,pin in zip(("forward","return"),(kernel,back),(ram,ram),prefixes,strict=True):
        seals[side] = pair["emit"](directory/side,body,init)
        k,r = kit["rescue_pair"](directory/side,rootfs.SLOT)
        need(digest(k)==pin and r==init, "pair "+side)
    need(seals["return"]==v2["RETURN"],"H3 exact return")
    return dict(p1=result["p1"], return_p1=volume.BBL, p1_build=result,
                p1_details=new, return_p1_details=prev, p1_manifest=digest(read(pdir/"SHA256SUMS")),
                rootfs=v2["RAM"], return_rootfs=v2["RAM"], cpio=cpio,
                forward=seals["forward"], rollback=seals["return"],
                forward_prefix=prefixes[0], return_prefix=prefixes[1],
                forward_prefix_00=digest(kernel.ljust(kit["KERNEL_PREFIX"],b"\x00")))


def build(lab,work,output,unified=False):
    profile, label = (UNIFIED, UNIFIED_LABEL) if unified else (PROFILE, LABEL)
    v2 = rx1.tools()
    src, fixed = volume.source(lab,v2)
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
    a,b = [verify_build(v2,base,old,path,unified) for path in builds]
    need(a==b,"build identity")
    artifacts,mods,notes,abi_report,symvers = a
    for key in [*artifacts,"obj/Module.symvers","obj/.config",
                *("modules/"+v2["LIB"]+"kernel/"+name for name in mods)]:
        need(not (builds[0]/key).samefile(builds[1]/key),"shared file "+key)
    named, details = image(v2,builds[0],dtb,label)
    need((named,details)==image(v2,builds[1],dtb,label),"identical kernels")
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        stage_info = stage(v2,directory,src,fixed,old,mods,named,old_image,dtb,ram_path,builds)
        if unified:
            need(stage_info["p1"] == RX_P1, "USB differs from RX2R")
        report = dict(schema=5, profile=profile, installed=False, signed_for_device=False,
                      physical_authorization=False, artifacts=artifacts, baseline=baseline,
                      module_notes=notes, changed_modules={k:mods[k] for k in HOOKS},
                      modules_digest=v2["inventory"](mods), return_modules_digest=v2["MODULES"],
                      config=v2["CONFIG"], symvers=symvers, return_symvers=v2["SYMVERS"],
                      compared_modules=len(mods), exports=EXPORTS, dtb=v2["DTB"],
                      return_notes=v2["BASE"]["notes"], label=label.decode(),
                      bbl_manifest=volume.MANIFEST, abi=abi_report,
                      rootfs_change=False, ext4=old[EXT],
                      resident_delta_B=details["resident_B"]-baseline["resident_B"],
                      image_delta_B=details["image_B"]-baseline["image_B"], **stage_info, **details)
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
                mac=artifacts[rx1.MAC], builds=2,p1_replicas=2,rootfs_copies=2,
                p1_catalogued=report["p1_details"]["catalogued"],checked_files=len(fixed),
                header_crc32=named[4:8].hex(), data_crc32=named[24:28].hex())


if __name__ == "__main__":
    os.umask(0o077)
    os.environ.update(LC_ALL="C",TZ="UTC")
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--unified",action="store_true",help="RX2R with exclusive GROW512")
    for name in ("lab","work","output"):
        cli.add_argument(name,type=Path)
    with redirect_stdout(sys.stderr):
        result=build(**vars(cli.parse_args()))
    sys.stdout.buffer.write(rx1.encode(result))
