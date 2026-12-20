#!/usr/bin/env python3
"""Check offline LCD build identities, generated config, loader ABI and envelopes."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess as sp
import sys

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
ETH = REPO / "tools/ethernet-consolidation"
MANIFEST = json.loads((ETH / "manifest.json").read_text())
BASE = "8862a08a48305f1b35a0b4e94f209da9ad6551fb"
RELEASE = "6.12.119-lcd-lab-revival-direct-services"
TRANSPORT = "extra/revival/algif_skcipher.ko"
DRIVER = MANIFEST["driver"]
DTB = "arch/arm/boot/dts/marvell/kirkwood-ts419-6282.dtb"
OBJECTS = [
    "drivers/dma/dmaengine", "drivers/dma/mv_xor",
    "crypto/async_tx/async_tx", "crypto/async_tx/async_memcpy",
    "crypto/async_tx/async_xor", "crypto/async_tx/async_pq",
    "crypto/async_tx/async_raid6_recov", "drivers/md/raid456",
    "drivers/md/raid5", "drivers/md/md-mod", "drivers/md/raid1",
    "drivers/md/raid0", "drivers/md/raid10", "crypto/xor",
    "lib/raid6/raid6_pq", "drivers/ata/sata_mv",
    "drivers/crypto/marvell/cesa/marvell-cesa", DRIVER[:-2],
]
CORE = "DMA_ENGINE DMA_ENGINE_RAID MV_XOR ASYNC_TX_ENABLE_CHANNEL_SWITCH MD MODULES MV643XX_ETH FTRACE".split()
PARITY = ("MD_RAID0 MD_RAID10 MD_RAID456 ASYNC_CORE ASYNC_MEMCPY ASYNC_XOR "
          "ASYNC_PQ ASYNC_RAID6_RECOV XOR_BLOCKS RAID6_PQ LIBCRC32C").split()
MODULAR = "BLK_DEV_MD MD_RAID1 CRYPTO_DEV_MARVELL_CESA CRYPTO_USER_API_HASH SATA_MV".split()
UNSET = ("DMATEST MODULE_UNLOAD MODVERSIONS DMA_API_DEBUG DMADEVICES_DEBUG FUNCTION_TRACER "
         "ASYNC_RAID6_TEST CRYPTO_USER_API_SKCIPHER").split()


def need(ok, what):
    if not ok:
        raise ValueError(what)


def run(*args):
    return sp.check_output(args, cwd=REPO, text=True).strip()


def sha(path):
    need(path.is_file(), path.name)
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def describe(path):
    return {"bytes": path.stat().st_size, "sha256": sha(path)}


def table(path):
    return {f.relative_to(path).as_posix(): describe(f)
            for f in sorted(path.rglob("*")) if f.is_file()}


def emit(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n")


def inputs():
    files = (REPO / "kernel/patches/6.12/series").read_text().splitlines()
    need(len(files) == 9 and files == [str(x.relative_to(REPO)) for x in
         sorted((REPO / "buildroot/board/ts419/patches/linux").glob("*.patch"))], "series")
    files += ["tools/ethernet-consolidation/" + f for f in
              ("lcd.config", "patches/C1.patch", "patches/C2.patch", "env.sh", "manifest.json")]
    files += ["buildroot/full-system/kernel/" + f for f in
              ("build-raid-modules.sh", "check-raid-modules.py", "build-direct.sh")]
    files += ["kit/build-kernel.sh", "kit/preflight-nor.py", "recovery/nor-lab/simulate.py",
              "buildroot/full-system/direct-rootfs1/pack.py",
              "buildroot/full-system/revival-smb-read-only", "kernel/patches/6.12/series"]
    run("git", "diff", "--exit-code", BASE, "--", *files)
    cross = os.environ["CROSS_COMPILE"]
    tools = {n: Path(cross+n) for n in ("gcc", "ld", "strip", "ar", "objdump", "nm", "objcopy", "as")}
    tools["cc1"] = Path(run(cross+"gcc", "-print-prog-name=cc1"))
    tools["gcc.br_real"] = Path(cross+"gcc.br_real")
    for name in ("bison", "flex", "m4", "gcc", "make", "depmod", "modinfo"):
        tools["host_"+name] = Path(shutil.which(name))
    bootlin = run(cross+"gcc", "--version").splitlines()[0]
    need("13.3.0" in bootlin, "Bootlin GCC")
    hashes = {k: describe(Path(os.environ[k])) for k in ("LINUX_ARCHIVE", "LCD_NET", "BUSYBOX", "P1")}
    need(hashes["P1"]["sha256"] == "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc", "r4 p1")
    return dict(base=BASE, patches=files[:9], source={f: sha(REPO / f) for f in files},
                profile="C1 -> C2 (R0, instrumentation off)", versions=dict(gcc=bootlin,
                ld=run(cross+"ld", "--version").splitlines()[0]),
                tools={k:sha(v) for k,v in tools.items()}, media=hashes,
                incumbent=table(Path(os.environ["INCUMBENT"])),
                env={k: os.environ[k] for k in ("ARCH", "KBUILD_BUILD_TIMESTAMP", "KBUILD_BUILD_HOST",
                                                "KBUILD_BUILD_USER", "KBUILD_BUILD_VERSION")})


def driver(work):
    profiles = MANIFEST["profiles"]
    for key in ("C1", "R0"):
        p = profiles[key]
        need(not p["flags"] and not p["lab"] and sha(ETH/p["file"]) == p["file_sha256"], key)
    need(sha(work/"src"/DRIVER) == profiles["R0"]["sha256"], "C2 source")
    need(sha(work/"historical/source"/DRIVER) == profiles["r4-firmware"]["sha256"], "r4 source")


def config(path):
    return dict(re.findall(r"^CONFIG_(\w+)=(.*)$", path.read_text(), re.M))


def check_config(work, profile):
    out = work/"historical/kernel" if profile == "REF" else work/profile
    expected = dict.fromkeys(CORE, "y") | dict.fromkeys(MODULAR, "m") | dict.fromkeys(UNSET, None)
    expected.update(dict.fromkeys(PARITY, None if profile == "REF" else "m"))
    expected["ASYNC_TX_DMA"] = "y" if profile == "ON" else None
    cfg = config(out/".config")
    auto = config(out/"include/config/auto.conf")
    header = dict(re.findall(r"^#define CONFIG_(\w+) (.+)$",
                              (out/"include/generated/autoconf.h").read_text(), re.M))
    for k,v in expected.items():
        need(cfg.get(k) == v and auto.get(k) == v, (profile, k, v, cfg.get(k), auto.get(k)))
        need(header.get(k) == ("1" if v == "y" else None) and
             header.get(k+"_MODULE") == ("1" if v == "m" else None), (profile, "autoconf", k))
    return {k:v or "n" for k,v in expected.items()}


def configs(work):
    md, off, on = [config(work/name/".config") for name in ("md", "OFF", "ON")]
    ref = config(ETH/"lcd.config")
    need(md == off and on == off | {"ASYNC_TX_DMA": "y"} and "ASYNC_TX_DMA" not in off, "pair")
    need(ref.items() <= off.items(), "baseline symbol removed")
    added = {k:v for k,v in off.items() if k not in ref}
    need(added == dict.fromkeys(PARITY, "m") | {"RAID6_PQ_BENCHMARK": "y"}, added)
    return dict(ref_to_off=added, off_to_on={"ASYNC_TX_DMA":"y"})


def symbols(path):
    return {line.split()[1] for line in path.read_text().splitlines()}


def modules(tree, out):
    cross = os.environ["CROSS_COMPILE"]
    exports = symbols(out/"Module.symvers")
    result = {}
    paths = {f.relative_to(tree).as_posix() for f in tree.rglob("*.ko")}
    index = dict(line.split(":", 1) for line in (tree/"modules.dep").read_text().splitlines())
    need(set(index) == paths, "depmod incomplete")
    for rel in sorted(paths):
        path = tree/rel
        data = run("modinfo", path)
        fields = {k.strip():v.strip() for k,v in re.findall(r"^([^:\n]+):(.*)$", data, re.M)}
        need(fields["vermagic"] == RELEASE+" ARMv5 p2v8", rel)
        imports = sorted(re.findall(r"^\s*U (\S+)$", run(cross+"nm", "-u", path), re.M))
        need(set(imports) <= exports, (rel, set(imports)-exports))
        deps = sorted(index[rel].split())
        need(set(deps) <= paths, rel)
        result[rel] = dict(imports=imports, deps=deps, declared=fields.get("depends", ""))
    return result


def code(obj):
    cross = os.environ["CROSS_COMPILE"]
    lines = run(cross+"size", "-A", obj).splitlines()
    sizes = {k:int(v) for k,v in re.findall(r"^(\.\S+)\s+(\d+)\s+\d+", "\n".join(lines), re.M)}
    return dict(describe(obj), sections=sizes)


def profile(work, name):
    ref = name == "REF"
    out = work/"historical/kernel" if ref else work/name
    tree = (out/"modroot" if ref else work/("stage-"+name))/"lib/modules"/RELEASE
    need((out/"include/config/kernel.release").read_text().strip() == RELEASE, "kernel release")
    mods = modules(tree, out)
    objects = {obj:code(out/(obj+".o")) for obj in OBJECTS}
    imported = mods["kernel/crypto/async_tx/async_tx.ko"]["imports"]
    for sym in ("dma_find_channel", "dmaengine_get"):
        need((sym in imported) == (name == "ON"), (name, sym, imported))
    files = [".config", "include/config/auto.conf", "include/generated/autoconf.h", "Module.symvers",
             "System.map", "arch/arm/boot/zImage", "vmlinux"]
    if not ref:
        files += [DTB, "modules.tar.gz"]
    return dict(config=check_config(work, name), release=RELEASE, vermagic=RELEASE+" ARMv5 p2v8",
                output={k:describe(out/k) for k in files}, modules=table(tree), abi=mods,
                sections=objects, kernel_exports=sum(line.split()[2] == "vmlinux" for line in
                                                     (out/"Module.symvers").read_text().splitlines()),
                exports=len(symbols(out/"Module.symvers")))


def envelope(work, name):
    kit = runpy.run_path(str(REPO/"kit/preflight-nor.py"))
    nor = kit["NOR"]
    pack = runpy.run_path(str(REPO/"buildroot/full-system/direct-rootfs1/pack.py"))
    out = work/name
    stage = out/"rescue"
    tree = work/("stage-"+name)/"lib/modules"/RELEASE
    z = (out/"arch/arm/boot/zImage").read_bytes()
    dtb = (out/DTB).read_bytes()
    offset = nor["check_dtb"](z+dtb, dtb)
    resident = nor["check_decompression"](z+dtb, offset, out/"vmlinux",
                                           out/"arch/arm/boot/compressed/vmlinux")
    need(0x8000+resident < pack["ROOTFS1_RAM"], "kernel overlaps RootFS1")
    image = nor["legacy"](z+dtb, 2, 0, nor["Z_ENTRY"], b"Revival Kirkwood direct")
    (stage/kit["KERNEL_NAME"]).write_bytes(image)
    names = sorted(f.name for f in stage.iterdir() if f.name != "SHA256SUMS")
    (stage/"SHA256SUMS").write_text("".join(f"{sha(stage/k)}  {k}\n" for k in names))
    kit["rescue_pair"](stage, pack["ROOTFS1_SLOT"])
    _, _, minimal = pack["module_files"](tree)
    _, groups, usb = pack["module_files"](tree, True)
    usb_extra = set(usb)-set(minimal)
    historical = work/"historical/kernel/modroot/lib/modules"/RELEASE
    _, ref_groups, ref_usb = pack["module_files"](historical, True)
    need(ref_groups == groups, "USB boot dependency list changed")
    current = {f.relative_to(tree):sha(f) for f in usb}
    previous = {f.relative_to(historical):sha(f) for f in ref_usb}
    need(set(previous) == set(current), "USB boot module set changed")
    return dict(assembled=table(stage), prefix_margin=kit["KERNEL_PREFIX"]-len(image),
                resident=resident, resident_margin=pack["ROOTFS1_RAM"]-0x8000-resident,
                kernel_slot_margin=0x200000-len(image), rootfs1_margin=pack["ROOTFS1_SLOT"]-
                (stage/"initramfs.cpio.gz").stat().st_size, usb_root_extras=len(usb_extra),
                usb_extra_raw_bytes=sum(f.stat().st_size for f in usb_extra), usb_groups=groups,
                usb_module_count=len(usb),
                usb_changed_modules=sorted(str(p) for p in previous if previous[p] != current[p]))


def inspect_p1():
    p1 = Path(os.environ["P1"])
    stats = run("dumpe2fs", "-h", p1)
    def field(name):
        return int(re.search("^"+name+r":\s+(\d+)", stats, re.M)[1])
    manifest = run("debugfs", "-R", "cat /usr/share/revival/samba-cesa/SHA256SUMS", p1)
    checked = {}
    for line in manifest.splitlines():
        match = re.fullmatch(r"([0-9a-f]{64})  ((?:usr|lib)/[a-zA-Z0-9_./-]+)", line)
        need(match and ".." not in match[2] and match[2] not in checked, "CESA manifest entry")
        data = sp.check_output(["debugfs", "-R", "cat /"+match[2], p1], stderr=sp.DEVNULL)
        need(data and hashlib.sha256(data).hexdigest() == match[1], "CESA readback "+match[2])
        checked[match[2]] = match[1]
    target = f"lib/modules/{RELEASE}/{TRANSPORT}"
    need(target in checked, "CESA transport not packaged in r4")
    return dict(free_blocks=field("Free blocks"), budget=field("Free blocks")-field("Reserved block count"),
                block=field("Block size"), inodes=field("Free inodes"), transport=checked[target],
                cesa_manifest=checked)


def transport(path):
    fields = ("vermagic", "name", "depends", "intree")
    meta = {k: run("modinfo", "-F", k, path) for k in fields}
    need(meta["name"] == "algif_skcipher" and meta["depends"] == "af_alg" and
         meta["vermagic"] == RELEASE+" ARMv5 p2v8", "transport identity")
    return dict(describe(path), **meta)


def review(work):
    driver(work)
    changes = configs(work)
    p1 = inspect_p1()
    rows = {name:profile(work,name) for name in ("REF","OFF","ON")}
    for name, row in rows.items():
        if name != "REF":
            row["boot"] = envelope(work, name)
        files = row["modules"]
        need(set(files) == set(rows["REF"]["modules"]), "tree composition changed")
        row["transport_matches_r4"] = files[TRANSPORT]["sha256"] == p1["transport"]
        if name != "REF":
            extra = work/("stage-"+name)/"lib/modules"/RELEASE/TRANSPORT
            ext = work/("ext-"+name)
            row["transport"] = transport(extra)
            row["external_trial"] = transport(ext/"portable.ko")
            row["intree_trial"] = transport(ext/"intree.ko")
            for f in ("stripped.ko", "portable.ko", "intree.ko"):
                need(sha(ext/f) != p1["transport"], "unexpected historical identity")
            full = work/("full-"+name)/"lib/modules"/RELEASE
            all_modules = modules(full, work/name)
            extras = {"kernel/crypto/sha256_generic.ko", "kernel/lib/crypto/libsha256.ko"}
            need(set(all_modules) == set(row["abi"]) | extras, "unexpected full module set")
            need(all(all_modules[k] == m and sha(full/k) == files[k]["sha256"]
                     for k, m in row["abi"].items()), "staging changed required modules")
            row["full_only"] = {k:dict(describe(full/k), **all_modules[k]) for k in extras}
            row["full_tree"] = table(full)
            need(row["transport_matches_r4"], "CESA manifest would reject transport")
        n = p1["block"]
        row["module_bytes"] = sum(x["bytes"] for x in files.values())
        row["file_blocks"] = sum((x["bytes"] + n - 1)//n for x in files.values())
        need(row["file_blocks"] < p1["budget"] and len(files) < p1["inodes"], "p1 capacity estimate")
        emit(work/"reports"/(name+".json"), row)
    baseline = (work/"historical/kernel/Module.symvers").read_text().splitlines()
    for name in ("OFF","ON"):
        need(sorted(baseline) == sorted((work/name/"Module.symvers").read_text().splitlines()),
             f"symbol table changed {name}")
    need(rows["OFF"]["output"][DTB] == rows["ON"]["output"][DTB], "DTB drift")
    def delta(a,b):
        return {key:sorted(k for k in rows[a][key] if rows[a][key][k] != rows[b][key][k])
                for key in ("output", "sections", "abi", "modules")}
    emit(work/"reports/compare.json", dict(p1=p1, configs=changes, ref_off=delta("REF","OFF"),
                                         off_on=delta("OFF","ON")))


if __name__ == "__main__":
    work, phase = Path(sys.argv[1]), sys.argv[2]
    pins = work/"reports/inputs.json"
    if phase == "inputs":
        pins.parent.mkdir()
        emit(pins, inputs())
    elif phase == "verify-inputs":
        need(json.loads(pins.read_text()) == inputs(), "input drift")
    elif phase == "driver":
        driver(work)
    elif phase == "configs":
        configs(work)
    elif phase in ("OFF","ON"):
        check_config(work,phase)
    elif phase == "review":
        review(work)
    else:
        sys.exit("unknown phase")
