# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a private RX2 USB handoff archive. Only ext4.ko changes in the CPIO."""
import stat
import struct
import zlib

from bbl import EXT, LIB, NF, RP, digest, need, read


SLOT = 9 << 20
LIMIT = 16 << 20
MEMBER = LIB.lstrip("/") + "kernel/" + EXT
ZIP_HEADER = bytes.fromhex("1f8b08000000000002ff")


def expand(slot):
    need(len(slot)==SLOT and slot.startswith(ZIP_HEADER), "RootFS1 header")
    stream = zlib.decompressobj(31)
    raw = stream.decompress(slot, LIMIT + 1)
    need(len(raw) <= LIMIT and stream.eof and not any(stream.unused_data), "RootFS1 padding or size")
    return raw, len(stream.unused_data)


def compress(raw):
    need(len(raw) <= LIMIT, "CPIO too large")
    stream = zlib.compressobj(9,zlib.DEFLATED,-15)
    data = ZIP_HEADER + stream.compress(raw) + stream.flush() + struct.pack("<II",zlib.crc32(raw),len(raw))
    need(len(data) <= SLOT, "RootFS1 overflow")
    slot = data.ljust(SLOT,b"\0")
    need(expand(slot)==(raw,SLOT-len(data)), "gzip round trip")
    return slot


def record(raw):
    pos, extent, paths = 0, None, set()
    while pos < len(raw):
        header = raw[pos:pos+110]
        need(len(header) == 110 and header[:6] == b"070701", "newc header")
        fields = [int(header[i:i+8],16) for i in range(6,110,8)]
        mode, size, n = fields[1], fields[6], fields[11]
        name = raw[pos+110:pos+110+n]
        need(n>=2 and len(name)==n and name[-1]==0 and 0 not in name[:-1], "newc name")
        key = name[:-1].decode("utf8")
        need(key not in paths, "duplicate member")
        paths.add(key)
        start = (pos+110+n+3)&~3
        end = (start+size+3)&~3
        need(end<=len(raw) and not any(raw[start+size:end]), "payload bounds")
        if key == MEMBER:
            need(stat.S_ISREG(mode) and fields[4] == 1, "private ext4 ELF")
            extent = (pos,start,start+size,end)
        if key == "TRAILER!!!":
            need(not size and not any(raw[end:]) and extent is not None, "trailer")
            return extent, end
        pos = end
    raise ValueError("missing trailer")


def swap(raw, old, module):
    (pos,start,stop,end), trailer = record(raw)
    need(raw[start:stop] == old and old != module and module.startswith(b"\x7fELF"), "wrong ext4")
    # Keep every original newc byte except c_filesize, data and alignment.
    changed = (raw[:pos+54] + f"{len(module):08X}".encode() + raw[pos+62:start]
               + module + b"\0"*((-len(module))%4) + raw[end:trailer])
    changed += b"\0"*((-len(changed))%512)
    (_,new_start,new_stop,_), _ = record(changed)
    need(new_start == start and changed[new_start:new_stop] == module, "ext4 relocation")
    return changed


def audit_entries(v2, src, dst, old, new, module):
    catalogue = v2["PACK"]["archive_entries"]
    first = list(catalogue(src))
    second = list(catalogue(dst))
    need(first and len(first)==len(second), "entry count")
    need([path for (path,*_) in first].count(MEMBER)==1, "unique ext4")
    for a,b in zip(first,second,strict=True):
        expected = (*a[:3],module) if a[0]==MEMBER else a
        need(expected == b, "metadata or payload " + a[0])
    # Preserve the three historical differences in the rescue archive. Its
    # NFSD and SUNRPC copies are unrelated to the two new modules in p1.
    expected = v2["check_cpio"](src,old)
    updated = v2["check_cpio"](dst,{**old,EXT:new[EXT]})
    need(expected == updated and EXT in updated["usb_root"], "USB-root manifest")
    need(all(k not in updated["usb_root"] for k in (NF, RP)), "NFS before switch")
    data = {n:b for n,_,_,b in second}
    launcher = data["sbin/revival-usb-root"]
    need(launcher.count(b"/sbin/revival-modules ")==1 and
         launcher.index(b"/sbin/revival-modules usb-root") < launcher.index(b"switch_root") and
         b"revival-modules" not in data["init"], "USB handoff")
    prefix = v2["LIB"]+"kernel/"
    modules = {n[len(prefix):]:digest(b) for n,b in data.items() if n.endswith(".ko")}
    changes = {k:v for k,v in modules.items() if new[k]!=v}
    need(changes == {**v2["OLD_CPIO"], NF:old[NF], RP:old[RP]}, "rescue-only delta")
    need(all(modules[k] == new[k] for k in updated["usb_root"]), "pre-switch delta")
    return dict(updated, rescue_only_deltas=changes, entries=len(first))


def create(v2, src, dst, old, new, replacement):
    stock = read(src,v2["RAM"])
    module = read(replacement,new[EXT])
    raw,_ = expand(stock)
    ext,_ = record(raw)
    original = raw[ext[1]:ext[2]]
    need(digest(original)==old[EXT], "ext4 stock")
    changed = swap(raw,original,module)
    need(swap(changed,module,original)==raw, "byte-exact reverse CPIO")
    slot = compress(changed)
    with dst.open("xb") as f:
        f.write(slot)
    new_raw, free = expand(read(dst,digest(slot)))
    need(new_raw==changed, "slot readback")
    catalogue = audit_entries(v2,src,dst,old,new,module)
    return dict(catalogue, rootfs=digest(slot), return_rootfs=v2["RAM"],
                archive_bytes=len(changed), before_bytes=len(raw), gzip_free_B=free,
                archive_sha256=digest(changed), reverse_cpio=True)
