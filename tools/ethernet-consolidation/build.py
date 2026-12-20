#!/usr/bin/env python3
"""Kbuild in the private tree from prepare.sh. Restore source on exit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent
LAB = json.loads((HERE / "inventory/inventory.json").read_text())["lab"]
HIST = {"r4-firmware": "r4-off", "r4-C0": "r4-c0-base", "c1-C0": "c1-c0-base", "c2-C0": "c2-c0-base"}
IMAGES = set(HIST) | {"C1", "R0", "ETH-H", "R1", "R1B"}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(root, sources, name, mode, src, obj, profile, dest):
    code = sources / (name + ".c")
    require(sha(code) == profile["sha256"], name)
    shutil.copyfile(code, src)
    target = root / mode
    flags = " ".join("-DCONFIG_MV643XX_ETH_" + f for f in profile["flags"])
    image = name in IMAGES and mode == "lcd"
    cmd = ["make", "-s", "-C", root / "linux", "O=" + str(target),
           "-j" + os.environ.get("JOBS", "4"), "W=1", "CFLAGS_mv643xx_eth.o=" + flags,
           "zImage" if image else obj]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    prefix = os.environ["CROSS_COMPILE"]
    paths = {".config": target / ".config", "mv643xx_eth.o": target / obj, "mv643xx_eth.c": src}
    if image:
        notes = dest / "notes"
        subprocess.run([prefix + "objcopy", "--dump-section", ".notes=" + str(notes),
                        target / "vmlinux", dest / "copy.elf"], check=True)
        (dest / "copy.elf").unlink()
        paths.update({"zImage": target / "arch/arm/boot/zImage", "notes": notes,
                      "vmlinux.symvers": target / "vmlinux.symvers"})
    hashes = {k: sha(v) for k, v in paths.items()}
    for key, path in paths.items():
        if path != dest / key:
            shutil.copyfile(path, dest / key)
    if mode == "lcd":
        for key in hashes:
            if key == ".config" or key == "vmlinux.symvers":
                require(hashes[key] == LAB["r4-off"]["files"][key], key)
            if name in HIST:
                require(hashes[key] == LAB[HIST[name]]["files"][key], name + " " + key)
    else:
        require("CONFIG_NETPOLL=y" in paths[".config"].read_text().splitlines(), mode)
    row = subprocess.check_output([prefix + "size", target / obj], text=True).splitlines()[-1]
    sizes = dict(zip(("text", "data", "bss"), map(int, row.split()[:3])))
    if image:
        sizes["zImage"] = paths["zImage"].stat().st_size
    return dict(bytes=sizes, sha256=hashes)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root", type=Path)
    cli.add_argument("out", type=Path)
    cli.add_argument("--profiles", nargs="+")
    cli.add_argument("--stable", type=Path, help="directory 6.12.119 from upstream/replay.py")
    args = cli.parse_args()
    root = args.root.resolve()
    require((root / "prepared").is_file(), root)
    manifest = json.loads((HERE / "manifest.json").read_text())
    src = root / "linux" / manifest["driver"]
    sources = root / "profiles"
    profiles = manifest["profiles"]
    if args.stable:
        sources = args.stable
        rows = json.loads((HERE / "upstream/host.json").read_text())["6.12.119"]
        profiles = {k: dict(sha256=v["driver_sha256"], lab=False, flags=[])
                    for k, v in rows.items() if k != "stock"}
    saved = root / "r4.c"
    require(sha(saved) == manifest["profiles"]["r4-firmware"]["sha256"] == sha(src), src)
    obj = manifest["driver"][:-1] + "o"
    out = args.out.resolve()
    out.mkdir()
    report = {}
    try:
        for name in args.profiles or profiles:
            profile = profiles[name]
            for mode in (["lcd"] if profile["lab"] and name != "R1B" else ["lcd", "netpoll"]):
                print(name, mode, flush=True)
                dest = out / (mode + "-" + name)
                dest.mkdir()
                report[dest.name] = build(root, sources, name, mode, src, obj, profile, dest)
    finally:
        shutil.copyfile(saved, src)
    (out / "arm.json").write_text(json.dumps(report, sort_keys=True, indent=2) + "\n")


if __name__ == "__main__":
    main()
