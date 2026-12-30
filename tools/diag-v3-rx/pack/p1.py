# SPDX-License-Identifier: GPL-3.0-or-later
"""Build a new OPT03-derived ext4 file, never mount it or modify the input."""
import os
from pathlib import Path
import struct
import subprocess as sp
from hashlib import sha256

OPT = "15f48fd49a89dfb23cb63842d48baa8e7992582166728f0e5dec9fc5e81bdbfa"
REL = "6.12.119-lcd-lab-revival-direct-services"
LIB = "/lib/modules/" + REL + "/"
NF = "fs/nfsd/nfsd.ko"
RP = "net/sunrpc/sunrpc.ko"
PINS = {
    NF: "f354a6573d35211f4c053befd1d162872ded137ea02c6eb7e837bae6ae72a662",
    RP: "f40c588ce4001e929ceaf089ad7c36733777a152d1778f7580b5f3500c72b14a",
}
S = 4096
BMAP = {NF: [*range(26671, 26703), 29798], RP: list(range(26751, 26824))}
SIZE = 128 << 20


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(blob):
    return sha256(blob).hexdigest()


def read(path, pin=None):
    need(path.is_file() and not path.is_symlink(), "regular file " + path.name)
    raw = path.read_bytes()
    need(pin is None or digest(raw) == pin, "digest " + path.name)
    return raw


def debug(img, cmd, epoch=None):
    need(img.is_file() and not img.is_symlink(), "regular image")
    args = ["debugfs"]
    env = dict(os.environ, LC_ALL="C", TZ="UTC")
    if epoch is not None:
        env["E2FSPROGS_FAKE_TIME"] = str(epoch)
        args.append("-w")
    result = sp.run([*args, "-R", cmd, img], capture_output=True, check=True, env=env)
    need(len(result.stderr.splitlines()) == 1, "debugfs " + cmd)
    return result.stdout


def verify_delta(before, after, data):
    """Allow just two file payloads, size/extent updates and libext2fs checksums."""
    need(len(before) == len(after) == SIZE and digest(before) == OPT, "OPT03")
    expected = bytearray(before)
    for k in PINS:
        need(digest(data[k]) == PINS[k], "ELF " + k)
        need((len(data[k])+S-1)//S == len(BMAP[k]), "block count")
        for i, block in enumerate(BMAP[k]):
            expected[block*S:(block+1)*S] = data[k][i*S:i*S+S].ljust(S, b"\0")
    # One group. The allocator consumes exactly the first new free block.
    struct.pack_into("<I", expected, 1024+12, 2969)
    struct.pack_into("<H", expected, S+12, 2969)
    byte, bit = divmod(BMAP[NF][-1], 8)
    need(not expected[17*S+byte] & (1 << bit), "block not free")
    expected[17*S+byte] |= 1 << bit
    n, r = 133*S, 133*S+13*256
    struct.pack_into("<I", expected, n+4, len(data[NF]))
    struct.pack_into("<I", expected, r+4, len(data[RP]))
    struct.pack_into("<I", expected, n+28, 264)
    struct.pack_into("<H", expected, n+42, 2)
    struct.pack_into("<IHHI", expected, n+64, 32, 1, 0, BMAP[NF][-1])
    # e2fsck -fn verifies the only unconstrained fields independently.
    for offset, length in ((2044,4),(S+24,2),(S+30,2),(S+56,2),
                           (n+124,2),(n+130,2),(r+124,2),(r+130,2)):
        expected[offset:offset+length] = after[offset:offset+length]
    need(expected == after, "unrelated p1 delta")
    return [i for i in [0,1,17,133,*BMAP[NF],*BMAP[RP]]
            if before[i*S:(i+1)*S] != after[i*S:(i+1)*S]]


def create(src, dst, modules):
    need(src.stat().st_size == SIZE, "size")
    base = read(src, OPT)
    data = {k: read(modules / k, pin) for k, pin in PINS.items()}
    for k in PINS:
        old = debug(src, "cat " + LIB + "kernel/" + k)
        need(b"".join(base[b*S:(b+1)*S] for b in BMAP[k])[:len(old)] == old, "map " + k)
    with dst.open("xb") as f:
        f.write(base)
    epoch = struct.unpack_from("<I", base, 1024+48)[0]
    # Allocate via libext2fs. Block 26703 immediately following NFSD belongs elsewhere.
    result = debug(dst, "bmap -a " + LIB + "kernel/" + NF + " 32", epoch)
    need(result.strip() == b"29798", "unexpected allocation")
    for k in PINS:
        debug(dst, f"sif {LIB}kernel/{k} size {len(data[k])}", epoch)
        blocks = debug(dst, f"blocks {LIB}kernel/{k}").split()
        need([int(v) for v in blocks] == BMAP[k], "allocation map " + k)
    with dst.open("r+b") as f:
        for k in PINS:
            for i, block in enumerate(BMAP[k]):
                f.seek(block*S)
                f.write(data[k][i*S:(i+1)*S].ljust(S,b"\0"))
    image = read(dst)
    changed = verify_delta(base, image, data)
    sp.run(["e2fsck", "-fn", dst], capture_output=True, check=True)
    for k in PINS:
        need(debug(dst, "cat " + LIB + "kernel/" + k) == data[k], "readback " + k)
    return dict(p1=digest(image), size=SIZE, allocated_block=BMAP[NF][-1],
                changed_blocks=len(changed), free_blocks=2969, e2fsck=True,
                module_bytes={k:len(v) for k,v in data.items()})


def catalogue(image, mods, fixed, v2):
    expected = {"kernel/" + k: v for k,v in mods.items() if k not in v2["OMITTED"]}
    expected[v2["EXTRA"]] = v2["S1"]
    dep = debug(image, "cat " + LIB + "modules.dep").decode().splitlines()
    need(len(dep) == len(expected) == 49 and
         {line.partition(":")[0] for line in dep} == expected.keys(), "catalogue")
    for line in dep:
        need(set(line.partition(":")[2].split()) <= expected.keys(), "missing dependency")
    for name,pin in {**{LIB+k:v for k,v in expected.items()}, **fixed}.items():
        need(digest(debug(image, "cat " + name)) == pin, "p1 " + name)
    return dict(catalogued=len(expected), modules_digest=v2["inventory"](expected),
                production_files_checked=len(fixed), files=fixed)
