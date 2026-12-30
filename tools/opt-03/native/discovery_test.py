#!/usr/bin/env python3
"""Replay the Discovery no-op proof against the stock shell and synthetic procfs."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess as sp
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent
REPLAY = runpy.run_path(str(HERE.parent / "discovery/replay.py"))
SRC = REPLAY["SOURCE"]
FLAGS = ["-std=c11", "-Os", "-Wall", "-Wextra", "-Werror", "-Wmissing-prototypes"]
write = REPLAY["write"]
RUNTIME = "run/revival-discovery"
WEB = "run/revival-observer-service/endpoint"
SMB = "run/revival-smb/managed.pid"
TCP = "proc/net/tcp"
HOST = "proc/sys/kernel/hostname"
PASSWORDS = "etc/passwd"
HELPER = "usr/libexec/revival/discovery-smb-listening"


def seed(root):
    """Populate an isolated NEW root. Only a host helper and mock daemons run."""
    old = os.umask(0o077)
    try:
        _setup(root)
    finally:
        os.umask(old)


def _setup(root):
    root = Path(root).absolute()
    root.mkdir(exist_ok=True)
    if any(root.iterdir()):
        raise ValueError("Serve una directory di prova vuota")
    test = SRC / "test-smb-listening.py"
    REPLAY["pinned"](test, REPLAY["FIXTURE"])
    helper = SRC / "discovery-smb-listening.c"
    REPLAY["pinned"](helper, REPLAY["HELPER"])
    # prepare() expects its helper one level above the temporary root.
    with TemporaryDirectory(dir=root) as name:
        work = Path(name)
        tree = work / "root"
        tree.mkdir()
        original, _ = REPLAY["versions"](work)
        sp.run(["gcc", *FLAGS, '-DTEST_ROOT="."', helper, "-o", work / "listener"], check=True)
        REPLAY["prepare"](tree, [], runpy.run_path(str(test)))
        write(tree / "refresh", REPLAY["adapt"](original))
        (tree / HELPER).parent.mkdir(parents=True, exist_ok=True)
        (work / "listener").rename(tree / HELPER)
        for obj in tree.iterdir():
            obj.rename(root / obj.name)
        (root / "bin/listener").unlink()
        (root / "bin/listener").symlink_to(root / HELPER)
        (root / "proc/245/exe").unlink()
        (root / "proc/245/exe").symlink_to(root / "usr/libexec/revival/samba-s1/smbd")
    write(root / HOST, (root / "host").read_text())
    write(root / "sys/class/net/eth0/ipv4", "10.0.2.15\n")
    write(root / PASSWORDS, "root:x:0:0:root:/:/bin/sh\nrevival-web:x:1002:1001:Test:/:/bin/false\n", 0o644)
    refresh(root, "+wsdd2 +avahi")
    refresh(root, "")


def refresh(root, expected):
    write(root / "events", "")
    sp.run(["busybox", "sh", "refresh", "refresh"], cwd=root, check=True, timeout=5)
    assert " ".join((root / "events").read_text().split()) == expected


def run(root, command):
    positive, negative = [], []

    def check(label, expected=0, move=None):
        paths = list((root / RUNTIME).rglob("*"))
        def state():
            return [(p, p.lstat().st_ino, p.lstat().st_mtime_ns) for p in paths]
        before = state()
        proc = sp.run([*command, *([move] if move else [])], cwd=root,
                      timeout=5, capture_output=True)
        assert proc.returncode == 0 and proc.stdout == f"{expected}\n".encode(), (
            label, proc.returncode, proc.stdout, proc.stderr)
        if not move:
            assert state() == before, label
        (positive if expected else negative).append(label)

    def alternate(path, text, label, expected=0):
        record = root / path
        initial = record.read_bytes()
        record.write_text(text)
        check(label, expected)
        record.write_bytes(initial)

    def replace(path, source, new, label):
        text = (root / path).read_text()
        assert source in text
        alternate(path, text.replace(source, new), label)

    check("stock positive", 1)
    with (root / RUNTIME / "lock").open("rb") as fp:
        fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check("lock busy")
    check("lock free", 1)
    for path in ("lock", "current", "avahi.conf", "services/smb.service",
                 "services/https.service", "wsdd2.pid", "avahi.pid"):
        p = root / RUNTIME / path
        p.rename(root / "held")
        check("missing " + path)
        assert not p.exists()
        p.symlink_to(root / "held")
        check("symlink " + path)
        p.unlink()
        (root / "held").rename(p)
        alternate(p, p.read_text() + "x", "corrupt " + path)
    for pid in (245, 246, 247):
        link = root / f"proc/{pid}/exe"
        target = link.readlink()
        link.unlink()
        check("dead " + str(pid))
        link.symlink_to(root / "other")
        check("foreign " + str(pid))
        link.unlink()
        link.symlink_to(target)
    link = root / "proc/245/exe"
    for variant in ["usr/sbin/smbd", "usr/libexec/revival/samba-cesa/smbd",
                    "usr/libexec/revival/samba-s1/smbd"]:
        link.unlink()
        link.symlink_to(root / variant)
        check(variant, 1)
    for value in ("1\n", "0245\n", "245", "245\n245\n", "245\x00\n", "9" * 36 + "\n"):
        alternate(SMB, value, repr(value))
    for value in ("eth1 10.0.2.15 dhcp", "eth0 10.0.2.15 bogus", "eth0 8.8.8.8 static",
                  "eth0 10.0.2.15 dhcp extra", "eth0 10.0.2.015 dhcp"):
        alternate("run/interface", value + "\n", value)
    alternate("run/interface", "eth0 10.0.2.15 static\n", "static", 1)
    alternate("sys/class/net/eth0/carrier", "0\n", "carrier")
    alternate("sys/class/net/eth0/ipv4", "10.0.2.16\n", "address")
    for value in ("TS-419-new", "host.", "-a", "a-", "a" * 64):
        alternate(HOST, value + "\n", value)
    for old, new in (("1002", "0"), ("1002", "1003"), ("revival-web", "other")):
        replace(PASSWORDS, old, new, "web account " + new)
    for old, new in (("eth0", "eth1"), (".15 ", ".11 "), ("8675", "8676"),
                     ("8675", "08675"), ("8675", "65536"), ("8675", "123"),
                     ("nas.local", "x x"), ("nas.local", "x" * 90)):
        replace(WEB, old, new, "endpoint " + new)
    alternate(WEB, (root / WEB).read_text().replace("nas.local", "-"), "alias dash", 1)
    for flag in ("revival-supervision/shutdown", "revival-supervision/maintenance",
                 "revival-network-edit/pending"):
        write(root / "run" / flag, "")
        check(flag)
        (root / "run" / flag).unlink()
    (root / WEB).chmod(0o600)
    check("endpoint mode")
    (root / WEB).chmod(0o644)
    os.link(root / WEB, root / "alias")
    check("endpoint hardlink")
    (root / "alias").unlink()
    (root / HELPER).chmod(0o600)
    check("listener helper disabled")
    (root / HELPER).chmod(0o700)
    for old, new in ((" 0A ", " 01 "), ("0F02000A:21E3", "00000000:21E3"),
                     ("0F02000A:01BD", "00000000:01BD"), (" 1002 ", " 1003 "),
                     ("12345", "12346"), ("12345", "12345x")):
        replace(TCP, old, new, "tcp " + new)
    tcp = (root / TCP).read_text()
    alternate(TCP, tcp.rstrip(), "partial TCP")
    alternate(TCP, "X" * 2048 + "\n" + tcp, "truncated TCP")
    alternate(TCP, tcp + tcp.splitlines(True)[1].replace(" 0A ", " 01 ") * 256, "256 TCP", 1)
    for path in (TCP, PASSWORDS):
        p = root / path
        p.rename(root / "held")
        os.mkfifo(p)
        check("invalid FIFO " + path)
        p.unlink()
        (root / "held").rename(p)
    for path in ("run/interface", SMB, WEB, PASSWORDS, RUNTIME + "/lock",
                 RUNTIME + "/avahi.conf", RUNTIME + "/current",
                 RUNTIME + "/services/https.service", RUNTIME + "/services/smb.service"):
        shutil.copyfile(root / path, root / "replacement")
        shutil.copymode(root / path, root / "replacement")
        check("replacement " + path, move=path)
    check("after replacement", 1)
    refresh(root, "")
    (root / TCP).write_text(tcp.replace("12345", "12346"))
    check("SMB loss")
    refresh(root, "-TERM 246 -HUP 247")
    check("HTTPS alone")
    (root / TCP).write_text(tcp)
    refresh(root, "+wsdd2 -HUP 247")
    check("restored", 1)
    return dict(positive=len(positive), fallback=len(negative))


def main():
    if not __debug__:
        raise SystemExit("Il replay richiede Python senza -O")
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--arm-cc", type=lambda p: Path(p).absolute())
    cli.add_argument("--qemu", type=lambda p: Path(p).absolute())
    args = cli.parse_args()
    if bool(args.arm_cc) != bool(args.qemu):
        cli.error("Specificare --arm-cc e --qemu insieme")
    os.umask(0o077)
    with TemporaryDirectory() as name:
        work = Path(name)
        root = work / "root"
        seed(root)
        for machine, compiler, emulator in [("host", "gcc", []),
                                             ("arm", args.arm_cc, [args.qemu, "-cpu", "arm926"])]:
            if not compiler:
                continue
            binary = work / machine
            sp.run([compiler, *FLAGS, "-Wl,--wrap=readlinkat", '-DSN_ROOT="."',
                    *(["-static"] if emulator else []), HERE / "discovery.c",
                    HERE / "discovery_test.c", "-o", binary], check=True)
            print(machine, json.dumps(run(root, [*emulator, binary]), sort_keys=True))


if __name__ == "__main__":
    main()
