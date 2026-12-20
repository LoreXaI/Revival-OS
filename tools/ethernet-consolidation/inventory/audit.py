#!/usr/bin/env python3
"""Read only pinned Git objects and optionally recheck the archived C-series images."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import zlib

BASE = "8e196b60a6d73fac3d5d5e93a74d8785533a9250"
CAND = "71e19781e4201df817714b7ea17e2b5a3f271e82"
ETH = "389ded37b221669903200be7f369efce8482325c"
PATCH = "kernel/patches/6.12/"
LAB = PATCH + "ethernet/"
DOC = "docs/evidence/v1.91-rc1/"
C0 = DOC + "tools/ethernet/c0/overlay.py"
PATHS = ["buildroot/board/ts419", "buildroot/board/firstboot", "buildroot/full-system/kernel",
         "buildroot/patches/linux", "kit", PATCH + "series", PATCH + "catalog.json",
         "kernel/upstream", "kernel/scripts/verify-patches.py"]
NAMES = ("r4-off", "r4-c0-base", "c1-c0-base", "c2-c0-base")
HERE = Path(__file__).resolve().parent
RECORD = HERE / "inventory.json"


def require(cond, message):
    if not cond:
        raise ValueError(message)


def digest(blob):
    return sha256(blob).hexdigest()


def elf_notes(blob):
    require(blob[:6] == b"\x7fELF\1\1", "expected ARM ELF32 LE")
    start = struct.unpack_from("<I", blob, 32)[0]
    width, count, names = struct.unpack_from("<HHH", blob, 46)
    entries = [struct.unpack_from("<10I", blob, start + width*i) for i in range(count)]
    table = entries[names][4]
    for e in entries:
        if blob[table+e[0]:table+e[0]+7] == b".notes\0":
            return blob[e[4]:e[4]+e[5]]
    raise ValueError("missing .notes")


def inventory(repo):
    def git(*args):
        return sp.check_output(("git", "-C", str(repo), *args))

    def show(rev, path):
        return git("show", rev + ":" + path)

    require(git("merge-base", CAND, ETH).decode().strip() == BASE, "base")
    for rev in (CAND, ETH):
        require(not git("diff", "--name-only", BASE, rev, "--", *PATHS), "build input drift " + rev)
    upstream = json.loads(show(BASE, "kernel/upstream/manifest.json"))
    require(upstream["sha256"].encode() in show(BASE, upstream["buildroot_hashes"]), "Linux pin")
    series = show(BASE, PATCH+"series").decode().splitlines()
    catalog = json.loads(show(BASE, PATCH+"catalog.json"))["patches"]
    require(len(series) == 9 and [p["file"] for p in catalog[:9]] == series, "order")
    inputs = []
    for i, patch in enumerate(catalog):
        require(digest(show(BASE, patch["file"])) == patch["sha256"], patch["file"])
        require(set(patch["requires"]) <= {p["id"] for p in catalog[:i]}, patch["id"])
        inputs.append({k: patch[k] for k in ("file", "class", "sha256", "id", "requires", "upstream")}
                      | {"series_index": i+1 if i < 9 else None})
    lab = git("ls-tree", "-r", "--name-only", ETH, "--", LAB).decode().splitlines()
    require(len([p for p in lab if p.endswith(".patch")]) == 11, "experimental count")
    tools = []
    for f in lab + [C0, "kernel/scripts/prepare-mv643xx-lab.sh"]:
        tools.append(dict(file=f, sha256=digest(show(ETH, f)),
                          last_change=git("log", "-1", "--format=%H", ETH, "--", f).decode().strip()))
    return dict(schema=1, base=BASE, candidate=CAND, ethernet=ETH, same_paths=PATHS,
                linux=upstream, catalog=inputs, experiments=tools), show


def check_campaign(images, show):
    with (images.parent / "images.tsv").open() as fp:
        rows = {r["stage"]: r for r in csv.DictReader(fp, delimiter="\t")}
    require(set(rows) == set(NAMES), "stages")
    checked = {}
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        driver = root / "mv643xx_eth.c"
        driver.write_bytes((images / "r4-off" / driver.name).read_bytes())
        overlay = root / "overlay.py"
        overlay.write_bytes(show(ETH, C0))
        for name in NAMES:
            row, folder = rows[name], images / name
            variant = name[:2]
            if variant != "r4":
                patch = {"c1": "c1-mv643xx-native-tx-credit.patch",
                         "c2": "c2-mv643xx-native-refill-credit.patch"}[variant]
                report = sp.check_output(("patch", "--batch", "--forward", "--fuzz=0",
                                          str(driver)), input=show(ETH, LAB+"experiments/"+patch),
                                         stderr=sp.STDOUT)
                require(b"offset" not in report and b"fuzz" not in report, patch)
            expected = driver
            if name != "r4-off":
                require((folder / "pristine.c").read_bytes() == driver.read_bytes(), name+" base")
                expected = root / (variant + ".c")
                sp.run((sys.executable, "-IB", str(overlay), variant, str(driver), str(expected)),
                       check=True)
            require(expected.read_bytes() == (folder / driver.name).read_bytes(), name+" source")
            files = (".config", "System.map", "vmlinux.symvers", "zImage", "vmlinux",
                     "compressed-vmlinux", driver.name, "mv643xx_eth.o", "notes")
            manifest = dict(line.split()[::-1] for line in (folder / "SHA256SUMS").read_text().splitlines())
            actual = {f: digest((folder / f).read_bytes()) for f in files}
            require(actual == manifest, name + " SHA256SUMS")
            for key, f in zip(("config", "driver", "object", "notes", "zImage"),
                              (".config", driver.name, "mv643xx_eth.o", "notes", "zImage"), strict=True):
                require(actual[f] == row[key + "_sha256"], key)
            require(elf_notes((folder/"vmlinux").read_bytes()) == (folder/"notes").read_bytes(),
                    name + " .notes")
            require(not (folder/"depmod-errors.txt").read_bytes(), name + " depmod")
            wrapper = (folder/"revival-direct.uImage").read_bytes()
            kernel = (folder/"zImage").read_bytes()
            magic, hcrc, _, length, _, _, dcrc = struct.unpack_from(">7I", wrapper)
            require(magic == 0x27051956 and length + 64 == len(wrapper) == int(row["wrapper_B"])
                    and digest(wrapper) == row["wrapper_sha256"], name+" wrapper")
            require(hcrc == zlib.crc32(wrapper[:4]+bytes(4)+wrapper[8:64])
                    and dcrc == zlib.crc32(wrapper[64:]), name+" CRC")
            require(wrapper[64:].startswith(kernel) and len(kernel) == int(row["zImage_B"]),
                    name+" payload")
            require(actual["notes"].encode() in show(ETH, DOC+"kernel-mv643xx-c-series-results.md"),
                    name+" physical")
            require(actual["zImage"].encode() in show(ETH, DOC+"tools/ethernet/c-series-qualification.md"),
                    name+" lab")
            checked[name] = dict(files=actual, pristine=digest(driver.read_bytes()),
                                 zImage_B=len(kernel), wrapper_B=len(wrapper),
                                 vmlinux_exports=len((folder/"vmlinux.symvers").read_bytes().splitlines()))
    for field in (".config", "vmlinux.symvers"):
        require(len({x["files"][field] for x in checked.values()}) == 1, field)
    return checked


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--images", type=Path, help="archived images directory next to images.tsv")
    parser.add_argument("--write", action="store_true", help="initial capture with --images")
    args = parser.parse_args()
    inventory_data, show = inventory(args.repo)
    if args.images:
        inventory_data["lab"] = check_campaign(args.images, show)
    if args.write:
        require(args.images, "missing images")
        with RECORD.open("x") as fp:
            json.dump(inventory_data, fp, indent=2, sort_keys=True)
            fp.write("\n")
    expected = json.loads(RECORD.read_text())
    for name in NAMES:
        record = expected["lab"][name]["files"]
        require(record["notes"].encode() in show(ETH, DOC+"kernel-mv643xx-c-series-results.md"),
                name+" published notes")
        require(record["zImage"].encode() in show(ETH, DOC+"tools/ethernet/c-series-qualification.md"),
                name+" published zImage")
    if not args.images:
        del expected["lab"]
    require(expected == inventory_data, "inventory mismatch")
    print("OK Git inputs, published zImage and .notes" + (", 4 local lab builds" if args.images else ""))


if __name__ == "__main__":
    main()
