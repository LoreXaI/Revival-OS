"""Read-only evidence audit. No device, boot, compilation or extraction on disk."""
from hashlib import sha256
import json
from pathlib import Path
import struct
import subprocess
import sys
import zlib


def digest(b):
    return sha256(b).hexdigest()


def need(cond):
    if not cond:
        raise ValueError("evidence mismatch")


def read(p, pin=None):
    need(p.is_file() and not p.is_symlink())
    b = p.read_bytes()
    if pin:
        need(digest(b) == pin)
    return b


def manifest(root, pin):
    lines = read(root / "SHA256SUMS", pin).decode().splitlines()
    for line in lines:
        sha, name = line.split()
        need(not Path(name).is_absolute() and ".." not in Path(name).parts)
        read(root / name, sha)
    return len(lines)


def tree(d):
    magic, size, pos, strings = struct.unpack_from(">4I", d)
    need(magic == 0xd00dfeed and size == len(d))
    names, props = [], {}
    while True:
        t, = struct.unpack_from(">I", d, pos)
        pos += 4
        if t == 1:
            end = d.index(0, pos)
            names.append(d[pos:end].decode())
            pos = (end+4) & ~3
        elif t == 2:
            names.pop()
        elif t == 3:
            n, k = struct.unpack_from(">II", d, pos)
            pos += 8
            s = strings+k
            key = "/".join(names)+"/"+d[s:d.index(0, s)].decode()
            need(key not in props)
            props[key] = d[pos:pos+n]
            pos = (pos+n+3) & ~3
        elif t != 4:
            need(t == 9 and not names)
            return props


def check_pins(stock, changed):
    a, b = tree(stock), tree(changed)
    diff = {k for k in a.keys() | b.keys() if a.get(k) != b.get(k)}
    required, refs = set(), []
    for port in (0, 1):
        key, = [k for k in a if k.endswith(f"/pmx-sata{port}/phandle")]
        branch = key.rsplit("/", 2)[0] + f"/pmx-ts419-sata{port}-act/"
        required.update([key, branch+"phandle", branch+"marvell,function", branch+"marvell,pins"])
        refs.append(a[key])
        need(b[branch+"phandle"] == a[key])
        need(b[branch+"marvell,function"] == f"sata{port}\0".encode())
        need(b[branch+"marvell,pins"] == f"mpp{15+port}\0".encode())
    need(diff == required)
    need(any("/sata@" in k and k.endswith("/pinctrl-0") and v == b"".join(refs)
             for k, v in b.items()))
    macs = [v for k, v in a.items() if k.endswith("/local-mac-address")]
    need(len(macs) == len(set(macs)) == 2 and all(len(v) == 6 for v in macs))
    return len(diff)


def wrapper(u, z, dtb):
    magic, crc, _, n, load, entry, payload_crc, os, arch, kind, comp = struct.unpack_from(">7I4B", u)
    need((magic, os, arch, kind, comp) == (0x27051956, 5, 2, 2, 0))
    need(n == len(u)-64 and u[64:] == z+dtb and entry == load == 0x4000000)
    need(zlib.crc32(u[:4]+bytes(4)+u[8:64]) == crc and zlib.crc32(u[64:]) == payload_crc)


def rescue(root, h):
    d = zlib.decompress(root, 31)
    pos = 0
    scripts = {}
    modules = {}
    while d[pos:pos+6] == b"070701":
        size = int(d[pos+54:pos+62],16)
        n = int(d[pos+94:pos+102],16)
        p = pos+110
        start = (p+n+3) & ~3
        path = d[p:p+n-1].lstrip(b"./")
        item = d[start:start+size]
        if path in (b"init", b"sbin/revival-usb-root"):
            scripts[path] = item.splitlines()
        if path.endswith(b".ko"):
            name = path.split(b"/")[-1].decode()
            src, = (h / "modroot").rglob(name)
            need(name not in modules)
            modules[name] = item == read(src)
        pos = (start+size+3) & ~3
    a, b = scripts[b"init"], scripts[b"sbin/revival-usb-root"]
    need(b"sysfs -o ro,nosuid,nodev,noexec sysfs /sys" in a[9])
    need(b"revival-usb-root.request" in a[43] and b"rm " in b[103])
    need(b"move /dev /newroot/dev" in b[89] and b"switch_root" in b[113])
    need(len(modules) == 25)
    need(sorted(k for k in modules if not modules[k]) == ["marvell-cesa.ko", "md-mod.ko"])
    storage = ["scsi_common", "scsi_mod", "bsg", "libata", "sd_mod", "pci-mvebu", "sata_mv"]
    need(all(modules[s+".ko"] for s in storage))
    return dict(sysfs_init="ro", auto_requests=1, expanded_B=len(d),
                matching_storage_modules=storage, matching_modules=sum(modules.values()),
                all_modules=len(modules), differences=["marvell-cesa", "md-mod"])


def boot(p1):
    pin = "f84e7320300dc3f706383d9da3c0f14327514caa1ff747437447821bc6e63794"
    need(p1.is_file() and not p1.is_symlink())
    with p1.open("rb") as f:
        h = sha256()
        for b in iter(lambda: f.read(1024**2), b""):
            h.update(b)
        need(h.hexdigest() == pin)
    def config(path):
        return subprocess.run(["debugfs", "-R", "cat "+path, str(p1)],
                              capture_output=True, check=True).stdout.splitlines()
    need(config("/etc/inittab")[18] == b"::sysinit:/bin/mount -a")
    need(config("/etc/fstab")[6].split()[:4] == [b"sysfs", b"/sys", b"sysfs", b"defaults"])
    sata = config("/etc/init.d/S37revival-sata")
    for module, line in zip((b"pci_mvebu", b"sata_mv", b"sd_mod"), sata[15:18]):
        need(b"modprobe "+module in line)
    return dict(sha256=pin, sysfs_fstab="defaults", live_verified=False)


def audit(h, sata, variant, t0, sources, p1):
    h_count = manifest(h, "25c6c51f764bbdff462937d08a42f11d090138c166557117980a39ad8a4dc340")
    manifest(variant / "pair", "6d799c93891628f3a8fe268452c765e2b5caf378bfb49fd5c40408a585175618")
    b = json.loads(read(variant / "receipt.json", "02917fc71141dac0b6f7166e9fa444f1ab8efc34d8721dd47d04d317563ca49f"))
    read(sata / "SATA-01B-ts419-6282.patch", b["patch"])
    for name,pin in b["inputs"].items():
        read(h / name, pin)
    for folder, pin in [
        ("", "d19d2a0c55562998196c35818fc13a834b636ee3b3cd182c75a4fbfd2279c362"),
        ("arm", "7e14f7fb519b6b0cb658b0e56774b7fade26070530f1a9fdba9b45e1a5a37837"),
        ("arm/image", "9bcde2ad5fcfe9d00e3faf9b07dbfba1af79ab55cc84bb88c42966968c848001"),
        ("arm/image/wrapper", "49015177f5e001b2f5de4feacdc06f85f5b9a9ecf116c79c9f59f334b454c8f8")]:
        manifest(t0 / folder, pin)
    a, im, w = [json.loads(read(t0 / "arm" / k / "result.json")) for k in ("", "image", "image/wrapper")]
    read(sources / "T0.c", a["input_sha256"]["active_source"])
    read(sources / "H3.c", a["input_sha256"]["h3"])
    read(t0 / "t0-h3-v4.patch", a["input_sha256"]["t0_patch"])
    for name in ("notes","zImage","vmlinux","System.map"):
        read(h / name, im["H3"][name])
    need(a["cases"]["active"]["sha256"] == im["T0"]["driver"])
    need(not w["images_saved"] and not w["booted"])
    stock = read(variant / "H3-control.dtb", w["dtb_sha256"])
    changed = read(variant / "H3-01B.dtb", b["dtb"])
    z = read(h / "zImage")
    root = read(h / "pair/RootFS1-stock.bin", w["rootfs1_sha256"])
    need(root == read(variant / "pair/RootFS1-stock.bin", b["pair"]["RootFS1-stock.bin"]))
    rows = []
    for mode in ("H3", "T0"):
        for suffix, dtb in (("",stock), ("+01B",changed)):
            length = im[mode]["zImage_B"]+64+len(dtb)
            if mode == "H3":
                u = read((variant if suffix else h) / "pair/revival-direct.uImage")
                wrapper(u,z,dtb)
                image_sha = digest(u)
                provenance = "archive_verified"
            else:
                image_sha = None if suffix else w["T0"]["wrapper_sha256"]
                provenance = "size_only" if suffix else "prior_in_memory_only"
            if not suffix:
                need((length, image_sha) == (w[mode]["wrapper_B"], w[mode]["wrapper_sha256"]))
            rows.append(dict(profile=mode+suffix, dtb_B=len(dtb), dtb_sha256=digest(dtb),
                             zImage_sha256=im[mode]["zImage"], notes_sha256=im[mode]["notes"],
                             wrapper_B=length, wrapper_sha256=image_sha, status=provenance,
                             prefix_margin_B=w["compared_prefix_B"]-length))
    return dict(profiles=rows, h3_files=h_count, rootfs1_sha256=digest(root),
                rescue=rescue(root,h), ordinary=boot(p1), changed_properties=check_pins(stock,changed),
                receipts_only_t0=dict(elf_sha256=im["T0"]["vmlinux"], driver_sha256=im["T0"]["driver"],
                    banks_B=a["cases"]["active"]["symbol_B"]["t0_banks"],
                    driver_bss_delta_B=a["delta_B"]["bss_B"],
                    resident_delta_B=im["T0"]["resident_B"]-im["H3"]["resident_B"]),
                fit_allowed=False, physical=False)


if __name__ == "__main__":
    print(json.dumps(audit(*map(Path,sys.argv[1:])), indent=2, sort_keys=True))
