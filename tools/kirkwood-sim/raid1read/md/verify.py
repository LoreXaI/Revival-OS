#!/usr/bin/env python3
"""Replay RR-LBA on private copies. No compiler, guest or block device required."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
MD = Path("drivers/md")
MODULES = "wiki/docs/testing/evidence/raid1-191/v1/modules.json"
PIN = {
    "modules": "ec47b5b9e887a18fd83c60cecf42e53324d4d8f382069812869d70432f3c56f9",
    "0008": "0f2bbe9ee88bcd66fbf8b08b894eed2f7730a3bebeb0e97d451f3d65d2abb2b0",
    "0009": "b37f345e5a6acb35b4910eae22454739c0a73a1c5b671cfb908a893dabc74d28",
    "md.h": "565409d156dd35bc098cc9090e8728c0e56633c9507b5e5f20d2c059a75c4dab",
    "raid1-10.c": "8dc5d835ab007bc2d36ca02206a3e371b4b8693af88ec2f5c39656591dfe7b0c",
    "raid1.h": "fe4831cd3b81710fae1966dd90319f4e1dd593ba4237aa7ad5c2ee5884ceef20",
    "RR-LBA.patch": "a739f33542e5c62194d48df776120ed30c1e446a128287f685a10e468bb01d1b",
    "rr": "bd6052a0c627fc7e290baddbfcca8cac64d2e9bc4a7ad6e972d994b88048710a",
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def apply(tree, patch, reverse=False):
    subprocess.run(["patch", "--batch", "--silent", "--fuzz=0", "-p1",
                    "-R" if reverse else "-N"], input=patch.read_bytes(),
                   check=True, cwd=tree)


def check_source(ref, rr):
    # When the selector defers, retain exactly the same dispatch and all callees.
    start = rr.index("/* Lab-only discriminator.")
    end = rr.index("struct read_balance_ctl {", start)
    gate = rr[start:end]
    require("module_param(read_region_kb, uint, 0600);" in gate, "interface")
    require("!rdev_readable(rdev, r1_bio) || rdev->raid_disk" in gate,
            "NULL handling before field access")
    require("return !!(r1_bio->sector & (kb << 1));" in gate, "parity")
    reduced = rr[:start] + rr[end:]
    for new, old in [
        ("#include <linux/major.h>\n", ""),
        ("int *max_sectors, bool retry)\n{\n\tunsigned int kb;", "int *max_sectors)\n{"),
        ("\tkb = READ_ONCE(read_region_kb);\n"
         "\tdisk = unlikely(kb && !retry) ? raid1_region_disk(conf, r1_bio, kb) : -1;\n"
         "\tif (disk < 0)\n\t\tdisk = choose_best_rdev(conf, r1_bio);",
         "\tdisk = choose_best_rdev(conf, r1_bio);"),
        ("read_balance(conf, r1_bio, &max_sectors,\n\t\t\t     err_path || r1bio_existed);",
         "read_balance(conf, r1_bio, &max_sectors);")
    ]:
        require(reduced.count(new) == 1, new)
        reduced = reduced.replace(new, old)
    require(reduced == ref, "unexpected edits outside the decision point")


def geometry():
    # Exhaust both periods across each 64 MiB unit. Include LBAs above 2 TiB.
    barrier = 1 << 17
    cases = 0
    for bit in range(7, 16):
        kb = 1 << bit
        for base in (0, 1 << 32):
            for lba in range(base, base + barrier):
                require(bool(lba & (kb << 1)) == ((lba // (2 * kb)) % 2), "parity")
                cases += 1
    # A BIO crossing a region stays whole. MD only splits at the native barrier.
    rows = []
    for region_kib, bio_kib in ((128, 256), (256, 256), (512, 1024),
                                (1024, 256), (16384, 256)):
        for phase_kib in (0, region_kib):
            members = [0, 0]
            lba = phase_kib * 2
            left = 2 * barrier
            while left:
                size = min(left, 2 * bio_kib)
                left -= size
                while size:
                    part = min(size, barrier - (lba % barrier))
                    members[int(bool(lba & (region_kib << 1)))] += part
                    size -= part
                    lba += part
            require(sum(members) == 2 * barrier, "sector conservation")
            rows.append(dict(region_KiB=region_kib, bio_KiB=bio_kib,
                             first_KiB=phase_kib, sectors=members))
    return dict(parity_cases=cases, synthetic_128MiB=rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linux", type=Path, help="6.12.119 before MD patches, after 0009 or after 0011")
    parser.add_argument("candidate", type=Path, help="candidate/1.91 a6c926c")
    parser.add_argument("--config", type=Path, help="optional H3 .config")
    args = parser.parse_args()
    manifest = args.candidate / MODULES
    require(digest(manifest) == PIN["modules"], "candidate manifest")
    src = json.loads(manifest.read_text())
    pins = dict(PIN, **src["sources"])
    pins.update({"0010": src["patches"]["LDMIA"], "0011": src["patches"]["U"],
                 "ldmia_u": src["variants"]["LDMIA-U"]["raid1"]["source"]})
    if args.config:
        require(digest(args.config) == src["config"], "H3 config")
    patchdir = args.candidate / "buildroot/board/ts419/patches/linux"
    patches = {}
    for key in ("0008", "0009", "0010", "0011"):
        patches[key], = patchdir.glob(key + "-*.patch")
        require(digest(patches[key]) == pins[key], key)
    rr = HERE / "RR-LBA.patch"
    require(digest(rr) == pins[rr.name], rr.name)
    with TemporaryDirectory() as tmp:
        tree = Path(tmp)
        local = tree / MD
        local.mkdir(parents=True)
        for name in ("md.c", "md.h", "raid1.c", "raid1.h", "raid1-10.c"):
            (local / name).write_bytes((args.linux / MD / name).read_bytes())
        if digest(local / "md.c") != pins["md.c"]:
            for key in ("0008", "0009"):
                apply(tree, patches[key])
        for name in ("md.c", "md.h", "raid1.h", "raid1-10.c"):
            require(digest(local / name) == pins[name], name)
        raid = local / "raid1.c"
        if digest(raid) == pins["raid1.c"]:
            for key in ("0010", "0011"):
                apply(tree, patches[key])
        require(digest(raid) == pins["ldmia_u"], "LDMIA-U")
        before = raid.read_text()
        apply(tree, rr)
        require(digest(raid) == pins["rr"], "RR-LBA")
        check_source(before, raid.read_text())
        apply(tree, rr, reverse=True)
        require(digest(raid) == pins["ldmia_u"], "reverse")
    print(json.dumps({"sha256": pins, "scope": "source and arithmetic only",
                      "reference_restored": True, **geometry()}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
