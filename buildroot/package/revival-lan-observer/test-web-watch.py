#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline web-watch check. No real lease, process, socket or certificate.
Run without arguments for host CC. For target use --cc CC --qemu QEMU
--root SYSROOT [--cflag=-I...] [--crypto LIBCRYPTO]. Only mocks are run.
"""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile

HERE = Path(__file__).resolve().parent
RUN = Path("run/revival-observer-service")
STORE = Path("var/lib/revival-state/observer")
LABEL = "fixture"
ALIAS = "revival-000000000001.local"
CERT = b"fixture-certificate\n" * 30
DIGEST = hashlib.sha256(CERT).hexdigest()
ADDR = (192, 168, 72, 22)
STAT = "123 (test ) child) S 42 " + "0 " * 17 + "245 0\n"

# Simulate a rename during observer_stamp and a child PID changing between
# samples. These hooks are compiled only in the scratch unit translation.
HARNESS = r"""
#define _GNU_SOURCE
#define _FILE_OFFSET_BITS 64
#define WEB_WATCH_FIXTURE 1
#define WEB_WATCH_ROUNDS 2
#include <sys/stat.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <string.h>
static void replace(const char *src, const char *dst)
{
    if (!access(src, F_OK) && rename(src, dst)) _exit(97);
}
static int fixture_stat(const char *path, struct stat *st)
{
    int rc = stat(path, st);
    if (!strcmp(path, "./run/revival-observer-service/stop") &&
        !access("new-stat", F_OK)) {
        replace("new-stat", "./proc/123/stat");
        return stat(path, st);
    }
    return rc;
}
static int fixture_lstat(const char *path, struct stat *st)
{
    if (!strcmp(path, "./proc/net/tcp")) _exit(96);
    if (!strcmp(path, "./run/revival-observer-service/tls-candidate.pem")) {
        replace("new-port", "./var/lib/revival-state/observer/auto-port");
        replace("new-trial", "./run/revival-observer-service/listener-trial");
    }
    return lstat(path, st);
}
#define stat(path, st) fixture_stat(path, st)
#define lstat(path, st) fixture_lstat(path, st)
#define main watch_main
#include "web-watch.c"
#undef main
int main(int argc, char **argv)
{
    sigset_t term;
    struct sigaction action;
    if (signal(SIGTERM, SIG_IGN) == SIG_ERR || sigemptyset(&term) ||
        sigaddset(&term, SIGTERM) || sigprocmask(SIG_BLOCK, &term, NULL)) return 98;
    int rc = watch_main(argc, argv);
    if (argc == 11 && (sigaction(SIGTERM, NULL, &action) || action.sa_handler != SIG_DFL ||
        sigprocmask(SIG_BLOCK, NULL, &term) || sigismember(&term, SIGTERM))) return 99;
    return rc;
}
"""

def write(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    path.chmod(mode)


def setup(root, address=ADDR, prefix=24, protocol="dhcp", dev="eth0", bind="auto",
          native=False):
    ip = ipaddress.IPv4Address(bytes(address))
    net = ipaddress.IPv4Network((ip, prefix), strict=False)
    endpoint = ip.packed[::-1].hex().upper() + ":20FB"
    row = f"  0: {endpoint} 00000000:0000 0A 0:0 00:0 0 1002 0 4231\n"
    write(root/"proc/net/tcp", "  sl local_address\n" + row)
    write(root/"proc/sys/kernel/hostname", LABEL+"\n")
    write(root/"proc/uptime", "123.45 88.99\n")
    write(root/"proc/123/stat", STAT)
    write(root/"run/interface", f"{dev} {ip} {protocol}\n")
    write(root/"mask", f"{net.netmask}\n")
    write(root/f"sys/class/net/{dev}/carrier", "1\n")
    (root/RUN).mkdir(mode=0o700, parents=True)
    store = root/STORE
    store.mkdir(mode=0o700, parents=True)
    if native:
        store = store/"native"
        store.mkdir(mode=0o700)
    write(store/"hostname", ALIAS+"\n")
    write(store/"server.crt", CERT)
    write(store/"auto-port", "8443" + ((" "+bind) if bind else "") + "\n")
    return ["123", dev, str(ip), str(net), LABEL, "8443", bind or "auto", ALIAS, DIGEST, "1002"]


def exercise(work, command):
    checks = {}
    def check(name, code=75, *, change=None, **options):
        assert name not in checks
        with tempfile.TemporaryDirectory(dir=work) as base:
            root = Path(base)
            argv = setup(root, **options)
            if change:
                change(root, argv)
            res = sp.run([*command, *argv], cwd=root, stdin=sp.DEVNULL,
                         capture_output=True, timeout=5)
            assert res.returncode == code and not res.stdout and not res.stderr, (
                name, code, res.returncode, res.stderr[:200])
            checks[name] = code

    check("base", 0)
    check("default", 0, bind="")
    check("native", 0, native=True, bind="eth0")
    check("address", 0, bind=str(ipaddress.IPv4Address(bytes(ADDR))))
    check("static", 0, address=(10, 4, 33, 2), prefix=8, protocol="static")
    check("eth1", 0, address=(172, 31, 255, 254), prefix=12, dev="eth1", bind="eth1")
    check("ll", 0, address=(169,254,1,1), prefix=16, protocol="link-local")
    check("ll-reserved", address=(169,254,0,1), prefix=16, protocol="link-local")
    check("ll-wrong", address=(169,254,1,1), prefix=24, protocol="link-local")
    check("non-private", address=(192,0,2,1))
    check("prefix-short", prefix=15)
    check("bind-other", bind="eth1")
    check("unknown-protocol", protocol="other")
    check("unmanaged", dev="eth2")
    check("changed-port", change=lambda d,a: a.__setitem__(5, "8444"))
    check("changed-network", change=lambda d,a: a.__setitem__(3, a[3]+"9"))
    check("changed-uid", change=lambda d,a: a.__setitem__(9, "1001"))
    check("bad-digest", change=lambda d,a: a.__setitem__(8, "0"*64))
    check("changed-label", change=lambda d,a: a.__setitem__(4, "different"))
    check("wrong-argc", change=lambda d,a: a.pop())
    check("gone", 3, change=lambda d,a: write(d/"proc/123/stat", STAT.replace(" S ", " Z ")))
    check("gone-at-stop", 3, change=lambda d,a: (write(d/RUN/"stop", ""),
            write(d/"proc/123/stat", STAT.replace(" S ", " Z "))))
    check("not-child", 3, change=lambda d,a: write(d/"proc/123/stat", STAT.replace("42 ", "43 ")))
    check("pid-reused", 3, change=lambda d,a: write(d/"new-stat", STAT.replace("245 ", "246 ")))
    check("unknown-pid", 74, change=lambda d,a: (d/"proc/123/stat").unlink())
    check("stop", 0, change=lambda d,a: (write(d/RUN/"stop", ""), (d/"mask").unlink()))
    for name in ("listener-trial", "tls-trial", "tls-candidate.pem"):
        check(name, change=lambda d,a: write(d/RUN/name, "trial\n"))
    check("imported", change=lambda d,a: write(d/STORE/"native-bundle.pem", b"fixture"))
    check("imported-native", native=True,
          change=lambda d,a: write(d/STORE/"native/native-bundle.pem", b"fixture"))
    check("port-replaced", change=lambda d,a: write(d/"new-port","8443 auto\n"))
    check("trial-created", change=lambda d,a: write(d/"new-trial","trial\n"))
    check("symlink", change=lambda d,a: (d/STORE/"native").symlink_to("missing"))
    check("hardlink", change=lambda d,a: os.link(d/STORE/"auto-port", d/"extra"))
    check("bad-base-mode", change=lambda d,a: (d/STORE).chmod(0o750))
    check("bad-port-mode", change=lambda d,a: (d/STORE/"auto-port").chmod(0o640))
    check("bad-lease-mode", change=lambda d,a: (d/"run/interface").chmod(0o644))
    for name, path, text in (
        ("lease", "run/interface", "invalid\n"),
        ("clock", "proc/uptime", "unknown\n"),
        ("lost-carrier", "sys/class/net/eth0/carrier", "0\n"),
        ("prefix-changed", "mask", str(ipaddress.IPv4Address(bytes((255,255,255,128))))+"\n"),
        ("prefix-gap", "mask", str(ipaddress.IPv4Address(bytes((255,255,0,128))))+"\n"),
        ("listener-missing", "proc/net/tcp", "sl\n"),
        ("reissued", STORE/"server.crt", b"changed"),
        ("oversize", STORE/"server.crt", b"x"*65537),
        ("stale-alias", STORE/"hostname","changed\n"),
        ("trailing", STORE/"auto-port","8443 auto \n"),
        ("missing-lf", STORE/"auto-port","8443 auto"),
        ("leading-zero", STORE/"auto-port","08443 auto\n"),
        ("extra-lf", STORE/"auto-port","8443 auto\n\n"),
        ("nul", STORE/"auto-port",b"8443 auto\0\n")):
        check(name, change=lambda d,a: write(d/path, text))
    for name, old, new in (("other-address", "20FB", "20FC"),
                           ("other-state", " 0A ", " 01 ")):
        def replace_tcp(d,a):
            path = d/"proc/net/tcp"
            write(path, path.read_text().replace(old,new))
        check(name, change=replace_tcp)
    return checks


def event_checks(work, runner, build):
    """Additional opt-in suite. Requires OpenSSL CLI with req -not_before."""
    from datetime import datetime, timezone, timedelta
    def compile_one(source, name, extra=()):
        exe=work/name
        sp.run([*build[0], *extra, str(HERE/source), *build[1], "-o", str(exe)], check=True)
        return [*runner, str(exe)]
    events=compile_one("test-web-watch-events.c", "events")
    identity=compile_one("web-tls-identity.c", "identity")
    watcher=compile_one("web-watch.c", "cycle-check",
                        ("-DWEB_WATCH_FIXTURE", "-DWEB_WATCH_ROUNDS=1"))
    scratch=work/"notifications"
    scratch.mkdir()
    args=setup(scratch)
    row=sp.run([*events, *args], cwd=scratch, capture_output=True, timeout=8, check=True)
    tag, timers, early, losses=row.stdout.decode().split()
    assert tag=="METRIC" and timers=="1" and int(early)>=4 and losses=="1"
    scratch=work/"certificates"
    scratch.mkdir()
    args=setup(scratch)
    now=datetime.now(timezone.utc)
    def clock(offset):
        return (now+timedelta(days=offset)).strftime("%Y%m%d%H%M%SZ")
    observed={}
    bundle=scratch/STORE/"native-bundle.pem"
    for state, first, last in (("future",1,2),("expired",-2,-1),("valid",-1,1)):
        sp.run(["openssl", "req", "-new", "-x509", "-newkey", "ec",
                "-pkeyopt", "ec_paramgen_curve:prime256v1", "-nodes", "-keyout", os.devnull,
                "-out", str(bundle), "-subj", "/CN=fixture", "-addext",
                "basicConstraints=critical,CA:FALSE", "-addext", "subjectAltName=DNS:"+ALIAS,
                "-not_before", clock(first), "-not_after", clock(last)], cwd=scratch,
               stdin=sp.DEVNULL, capture_output=True, timeout=5, check=True)
        bundle.chmod(0o600)
        # Any imported identity delegates to the original evaluator, even if valid.
        w=sp.run([*watcher, *args], cwd=scratch, timeout=5, capture_output=True)
        assert w.returncode==75
        prefix=[str(bundle),args[2],ALIAS,LABEL]
        desc=sp.run([*identity,"describe",*prefix],cwd=scratch,timeout=5,
                    capture_output=True,check=True)
        assert json.loads(desc.stdout)["status"]==state
        rc=sp.run([*identity,"usable",*prefix],cwd=scratch,timeout=5,capture_output=True)
        assert rc.returncode==(0 if state=="valid" else 2)
        observed[state]=dict(watch=w.returncode,usable=rc.returncode)
    return dict(imported=observed, notifications="pass", deadline="pass",
                malformed="pass", overflow="pass", route_buffers="pass")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cc", default="cc")
    parser.add_argument("--cflag", action="append", default=[])
    parser.add_argument("--crypto", default="-lcrypto")
    parser.add_argument("--qemu")
    parser.add_argument("--root")
    parser.add_argument("--events", action="store_true", help=event_checks.__doc__)
    args = parser.parse_args()
    if not __debug__ or bool(args.qemu) != bool(args.root):
        parser.error("keep assertions enabled, pair --qemu with --root")
    with tempfile.TemporaryDirectory() as name:
        work = Path(name)
        src = work/"harness.c"
        src.write_text(HARNESS)
        exe = work/"watch"
        sp.run([args.cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                *args.cflag, "-I", str(HERE), str(src), args.crypto, "-o", str(exe)], check=True)
        cmd = [args.qemu, "-cpu", "arm926", "-L", args.root] if args.qemu else []
        checks = exercise(work, [*cmd, str(exe)])
        result={"checks": checks, "total": len(checks)}
        if args.events:
            base=[args.cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", *args.cflag]
            result["events"]=event_checks(work,cmd,(base,[args.crypto]))
    print(json.dumps(result, sort_keys=True))


if __name__ == "__main__":
    main()
