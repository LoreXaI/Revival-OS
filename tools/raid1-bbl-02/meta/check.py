#!/usr/bin/env python3
"""Offline only. Invoke the regular-file-only test build, never a live device."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import tempfile

SECTOR = 512
PAGE = 4096
WIDE = 3903891384
SMALL = 131072
UUID = "823515d0:812925cf:e9fe7bda:4726621c"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def put(sb, offset, fmt, value):
    struct.pack_into("<" + fmt, sb, offset, value)


def checksum(sb):
    put(sb, 216, "I", 0)
    maximum = struct.unpack_from("<I", sb, 220)[0]
    check(2 <= maximum <= 1920, "max_dev")
    raw = sb[:256 + 2 * maximum]
    if len(raw) % 4:
        raw += b"\x00\x00"
    total = sum(v[0] for v in struct.iter_unpack("<I", raw))
    put(sb, 216, "I", ((total & 0xffffffff) + (total >> 32)) & 0xffffffff)


def location(n, version):
    return (n - 16) & ~7 if version == 10 else 8


def member(role, *, n=SMALL, version=10, ready=False, bitmap=False):
    sb = bytearray(PAGE)
    s = location(n, version)
    data = 0 if version == 10 else 2048
    used = s - 256 if not data else n - data
    sb[16:32] = bytes.fromhex(UUID.replace(":", ""))
    sb[32:40] = b"(none):0"
    sb[168:184] = bytes([20 + role]) * 16
    for i, t, v in ((0,"I",0xa92b4efc), (4,"I",1), (64,"Q",8), (72,"I",1),
                    (80,"Q",used), (92,"I",2), (128,"Q",data), (136,"Q",used),
                    (144,"Q",s), (160,"I",role), (192,"Q",9), (200,"Q",19),
                    (208,"Q",2**64 - 1), (220,"I",3)):
        put(sb, i, t, v)
    if bitmap:
        put(sb, 8, "I", 1)
        put(sb, 96, "i", -16 if version == 10 else 8)
    if ready:
        put(sb, 186, "H", 8)
        put(sb, 188, "i", -8 if version == 10 else 16)
    sb[256:262] = b"\0\0\1\0\xff\xff"
    checksum(sb)
    return sb


def stage(path, n, sb, log=bytes(PAGE), version=10):
    s = location(n, version)
    with path.open("wb") as file:
        file.truncate(n * SECTOR)
        file.seek(SECTOR * (s - 8 if version == 10 else s + 16))
        file.write(log)
        file.seek(SECTOR * s)
        file.write(sb)


def sample(src, n):
    check(stat.S_ISREG(src.lstat().st_mode), "guest file")
    with src.open("rb") as file:
        file.seek(478)
        offset, length = struct.unpack("<8xII", file.read(16))
        check((offset, length) == (2048, n), "guest partition geometry")
        file.seek(SECTOR * (offset + location(n, 10) - 8))
        data = file.read(2 * PAGE)
    check(len(data) == 2 * PAGE, "guest metadata")
    return data


def run(cmd, root, guest):
    pair = [root / "member0", root / "member1"]
    calls = {}
    events = {}

    def invoke(action, expected, archive=root, nodes=pair):
        r = subprocess.run([*cmd, action, *nodes, archive], text=True, capture_output=True,
                           timeout=12, check=False)
        label = f"{action}-{expected}"
        calls[label] = calls.get(label, 0) + 1
        if expected == "refused":
            check(r.returncode == 1 and not r.stdout, (label, r))
            return ""
        check(r.returncode == 0 and r.stdout.count("\n") == 1, (label, r))
        status, token, uuid = r.stdout.strip().split(" ")
        check(status == expected and len(token) == 64 and
              set(token) <= set("0123456789abcdef"), (label, r))
        if expected in ("legacy", "ready", "mixed"):
            check(uuid == UUID and int(token,16) != 0, (label, r))
        return token

    def init(**kw):
        for i, node in enumerate(pair):
            stage(node, kw.get("n", SMALL), member(i, **kw), version=kw.get("version", 10))

    for version in (10, 12):
        for bitmap in (False, True):
            init(version=version, bitmap=bitmap, ready=True)
            invoke("plan", "ready")
            invoke("save", "refused")
            init(version=version, bitmap=bitmap)
            invoke("plan", "legacy" if version == 10 and not bitmap else "unsupported")
    for ready in (True, False):
        for sync in (0, 2048):
            for i, node in enumerate(pair):
                sb = member(i, ready=ready)
                put(sb, 208, "Q", sync)
                checksum(sb)
                stage(node, SMALL, sb)
            invoke("plan","risk" if sync else "ready" if ready else "legacy")
            invoke("save","refused")
            invoke("verify","refused")
            invoke("reconcile","refused")
    for fill in (0x00, 0xff):
        for i, node in enumerate(pair):
            stage(node, SMALL, member(i), bytes([fill]) * PAGE)
        invoke("plan", "legacy")
    for i in (0, 1):
        init()
        stage(pair[i], SMALL, member(i, ready=True))
        invoke("plan", "mixed")
        invoke("save", "refused")
        invoke("verify", "refused")
    for i in (0, 1):
        init()
        for where, fmt, value, status in (
            (0,"I",1,"unsupported"), (4,"I",2,"unsupported"), (8,"I",8,"risk"),
            (8,"I",9,"risk"), (8,"I",4,"unsupported"), (8,"I",16,"unsupported"),
            (8,"I",2,"unsupported"), (12,"I",1,"unsupported"), (16,"B",1,"risk"),
            (72,"I",5,"unsupported"), (76,"I",1,"unsupported"),
            (80,"Q",SMALL - 20,"unsupported"), (92,"I",3,"unsupported"),
            (124,"I",1,"unsupported"), (128,"Q",8,"unsupported"),
            (136,"Q",2**64-1,"unsupported"), (144,"Q",56,"unsupported"),
            (160,"I",3,"unsupported"), (164,"I",1,"risk"), (184,"B",1,"unsupported"),
            (185,"B",1,"unsupported"), (186,"H",8,"unsupported"),
            (188,"i",-8,"unsupported"), (200,"Q",18,"risk"),
            (208,"Q",0,"risk"), (224,"B",1,"unsupported"),
            (256,"H",1,"unsupported"), (260,"H",65534,"unsupported")):
            sb = member(i)
            put(sb, where, fmt, value)
            checksum(sb)
            stage(pair[i], SMALL, sb)
            invoke("plan", status)
        for offset in (216,220,221):
            sb = member(i)
            sb[offset] ^= 0x80
            stage(pair[i], SMALL, sb)
            invoke("plan", "unsupported")
        stage(pair[i], SMALL, member(i), bytes(PAGE-1) + b"\x01")
        invoke("plan", "risk")
        invoke("save", "refused")
        stage(pair[i], SMALL, member(1-i))
        invoke("plan", "risk")
        stage(pair[i], SMALL, member(i))
        with pair[i].open("r+b") as f:
            f.seek(8*SECTOR)
            f.write(member(i, version=12, ready=True))
        invoke("plan", "unsupported")

    init()
    invoke("plan", "refused", nodes=[pair[1], pair[1]])
    (root/"symlink").symlink_to(pair[1])
    invoke("plan", "refused", nodes=[pair[0],root/"symlink"])
    folder = root/"archive"
    folder.mkdir(mode=0o700)
    folder.chmod(0o755)
    invoke("save", "refused", folder)
    folder.chmod(0o700)
    alias = root/"alias"
    alias.symlink_to(folder)
    invoke("save", "refused", alias)
    wrong = root/"not-a-member"
    wrong.write_bytes(b"untouched")
    (folder/"role0.bin").symlink_to(wrong)
    invoke("save", "refused", folder)
    check(wrong.read_bytes()==b"untouched", "existing data changed")
    (folder/"role0.bin").unlink()
    current = invoke("plan","legacy")
    check(invoke("save","legacy",folder,nodes=pair[::-1])==current,"role ordering")
    invoke("save","refused",folder)
    invoke("verify","refused",folder)
    check(invoke("reconcile","legacy",folder)==current, "unchanged")
    for pos in (0,1):
        init()
        stage(pair[pos], SMALL, member(pos, ready=True))
        check(invoke("reconcile","mixed",folder)==current, "one side")
        invoke("verify","refused",folder)
        for i in (0,1):
            sb = member(i, ready=i==pos)
            sb[320] ^= 1
            stage(pair[i], SMALL, sb)
            invoke("reconcile","refused",folder)
            stage(pair[i], SMALL, member(i, ready=i==pos))
    init(ready=True)
    check(invoke("verify","ready",folder)==current,"confirmation")
    check(invoke("reconcile","ready",folder)==current,"completed")
    for name in ("role0.bin","role1.bin","manifest"):
        path = folder / name
        raw = path.read_bytes()
        check(stat.S_IMODE(path.stat().st_mode) == 0o600, "archive mode")
        path.write_bytes(raw[:-1])
        invoke("verify","refused",folder)
        path.write_bytes(raw[:-1] + bytes([raw[-1] ^ 1]))
        invoke("verify","refused",folder)
        path.write_bytes(raw)
        path.chmod(0o644)
        invoke("verify","refused",folder)
        invoke("reconcile","refused",folder)
        path.chmod(0o600)
    for off in (192,200,344,4095):
        for i, node in enumerate(pair):
            sb = member(i, ready=True)
            sb[off] ^= 2
            checksum(sb)
            stage(node, SMALL, sb)
        invoke("plan","ready")
        invoke("verify","refused",folder)
        invoke("reconcile","refused",folder)
    init(ready=True)
    stage(pair[1], SMALL, member(1,ready=True), b"\xff"*PAGE)
    invoke("plan","ready")
    invoke("verify","refused",folder)
    invoke("reconcile","refused",folder)
    init(n=WIDE)
    invoke("reconcile","refused",folder)
    wide = root/"wide"
    wide.mkdir(mode=0o700)
    token = invoke("save","legacy",wide)
    init(n=WIDE, ready=True)
    check(token != current and invoke("verify","ready",wide)==token, "64-bit offsets")
    events["wide"] = dict(logical_sectors=WIDE, size=WIDE-272, super_offset=WIDE-16,
                          token=token)
    if guest:
        for before, after, n in (("seed1","m1",SMALL),("exact","exact-migrate",SMALL),
                                 ("wide","wide-migrate",WIDE)):
            dest = root/("guest-"+before)
            dest.mkdir(mode=0o700)
            evidence = {}
            for label, action, status in ((before,"save","legacy"),(after,"verify","ready")):
                hashes = []
                for i,path in enumerate(pair):
                    data = sample(guest/label/path.name,n)
                    hashes.append(sha(data))
                    stage(path,n,data[PAGE:],data[:PAGE])
                check(invoke("plan",status) == invoke(action,status,dest,nodes=pair[::-1]), label)
                evidence[label] = hashes
            events["guest-"+before]=evidence
    return dict(result="pass",calls=calls,total=sum(calls.values()),proof=events)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--guest",type=Path)
    parser.add_argument("command",nargs=argparse.REMAINDER)
    args = parser.parse_args()
    check(args.command, "supply fixture command")
    os.umask(0o077)
    with tempfile.TemporaryDirectory() as tmp:
        result = run(args.command,Path(tmp),args.guest)
    print(json.dumps(result,sort_keys=True,indent=2))
