#!/usr/bin/env python3
"""Offline IPv4 and autonomous observer regression. Only synthetic local files.

Optional --reference OLD_POLICY repeats the same checks against a pinned copy.
--trace counts process creations in one LAN check plus one TLS observer-cycle.
The shell and the TLS cycle are real, network and identity sources are fixtures.
No service, network or live state is used. Do not infer guest timing or cost.
"""
import argparse
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
COMMON = HERE.parents[2] / "recovery/firstboot-qualification/network-common"


def ipv4(octets):
    """Build synthetic hosts in each network class required by the LAN policy."""
    return str(ipaddress.IPv4Address(bytes(octets)))


ADDRESS = ipv4((192, 168, 17, 45))
EXPECTED_NETWORK = ipaddress.IPv4Network(f"{ADDRESS}/21", strict=False)
LEASE = f"eth0 {ADDRESS} dhcp 21"
CERT = b"synthetic fixture\n"
DIGEST = hashlib.sha256(CERT).hexdigest()


def put(p, value):
    p.write_bytes(value if isinstance(value, bytes) else value.encode())
    p.chmod(0o600)


def fixture(root, policy, busybox):
    (root / "bin").mkdir()
    for app in "sh cat ls awk grep cmp sha256sum cut stat mv cp".split():
        (root / "bin" / app).symlink_to(busybox or shutil.which(app))
    for directory in ("run/revival-observer-service", "state/observer"):
        (root / directory).mkdir(parents=True, mode=0o700)
    # Use the caller-owned temporary files with the same mode and link checks.
    source = policy.read_text().replace("$3==0", f"$3=={root.stat().st_uid}")
    source = source.replace("$4==0", f"$4=={root.stat().st_gid}")
    source = (source.replace("/etc/revival/network-common", "./network-common")
              .replace("/run/interface", "./interface")
              .replace("/usr/libexec/revival/network-native current", "current")
              .replace("/sys/class/net/$device/carrier", "./carrier"))
    put(root / "policy", source)
    put(root / "network-common", COMMON.read_bytes())
    put(root / "interface", "fixture\n")
    put(root / "carrier", "1\n")
    put(root / "uptime", "100.25 20.00\n")
    put(root / "state/observer/auto-port", "8443 auto\n")
    put(root / "state/observer/hostname", "revival-112233445566.local\n")
    put(root / "state/observer/server.crt", CERT)

    # Retain exactly the non-mutating observer branch and the two real stamps.
    tls, marker, _ = (HERE / "revival-web-tls").read_text().partition(
        "\n/usr/sbin/revival-state require")
    assert marker and 'if [ "$verb" = observer-cycle ]' in tls
    tls = (tls.replace("export PATH=/usr/sbin:/usr/bin:/sbin:/bin", "export")
           .replace("/usr/lib/revival/web-access-policy.sh", "./policy")
           .replace("run=/run/", "run=./run/")
           .replace("state=/var/lib/revival-state", "state=./state")
           .replace("/proc/uptime", "./uptime").replace("/proc/sys/kernel/hostname", "./unused")
           .replace('$(id -u)', '0')
           .replace("/usr/libexec/revival-observer/web-tls-identity", "./unused-tool")
           .replace("/usr/libexec/revival-observer/web-certificate", "./unused-cert"))
    put(root / "tls", """stat() {
    command stat "$@" || return 1
    if [ "$MUTATE" = yes ] && [ ! -e replaced ]; then
        cp -p state/observer/auto-port staging &&
            mv -f staging state/observer/auto-port && : > replaced || return 1
    fi
}
""" + tls)
    put(root / "cycle", """set -efu
. ./policy
current() { [ "$LEASE" != fail ] && printf '%s\\n' "$LEASE"; }
case "$1" in
    network) valid_web_network "$2" ;;
    lan) web_current_lan ;;
    cycle)
        observed=$(web_current_lan) || exit 1
        [ "$observed" = "$EXPECTED" ] || exit 3
        selected=$(sh ./tls observer-cycle eth0 "$2" fixture) || {
            rc=$?
            [ -z "$selected" ] || printf '%s\\n' "$selected"
            exit "$rc"
        }
        printf '%s\\n' "$selected"
        ;;
esac
""")


def run(root, *args, lease=LEASE, expected=0, mutate=False, trace=False):
    env = dict(PATH=str(root / "bin"), LC_ALL="C", LEASE=lease,
               EXPECTED=f"eth0 {ADDRESS} {EXPECTED_NETWORK}", MUTATE="yes" if mutate else "no")
    cmd = ["./bin/sh", "./cycle", *args]
    if trace:
        cmd = [shutil.which("strace"), "-f", "-qq", "-e", "trace=clone,clone3,fork,vfork",
               "-o", "calls", *cmd]
    p = subprocess.run(cmd, env=env, cwd=root, stdin=subprocess.DEVNULL,
                       capture_output=True, timeout=5)
    assert p.returncode == expected, (args, lease, p.returncode, p.stdout, p.stderr)
    return p.stdout


def exercise(policy, busybox, trace):
    with tempfile.TemporaryDirectory() as name:
        d = Path(name)
        fixture(d, policy, busybox)
        tests = 0
        for ip, lower in ((ipv4((10, 129, 255, 254)), 8),
                          (ipv4((172, 17, 31, 41)), 12), (ADDRESS, 16)):
            for bits in sorted({lower-1, lower, lower+1, 21, 24, 25, 30, 31, 32}):
                net = ipaddress.IPv4Network(f"{ip}/{bits}", strict=False)
                lease = f"eth1 {ip} static {bits}"
                out = run(d, "lan", lease=lease, expected=int(bits < lower))
                assert out == (f"eth1 {ip} {net}\n".encode() if bits >= lower else b"")
                tests += 1
        first = ipv4((10, 0, 0, 0))
        second = ipv4((172, 16, 0, 0))
        third = ipv4((192, 168, 0, 0))
        for cidr in (f"{first}/8", f"{second}/12", f"{third}/16",
                     f"{ipv4((172, 31, 255, 255))}/32"):
            assert not run(d, "network", cidr)
            tests += 1
        invalid_octet = ".".join(map(str, (10, 0, 256, 0)))
        for cidr in ("", f"{first}/8\n{first}/8", f"{first}/8\n", f"{first}/8/2",
                     f"{ipv4((10, 0, 0, 1))}/8", f"{first}/08", f"{ipv4((172, 32, 0, 0))}/12",
                     f"{third}/15", f"{invalid_octet}/24", f"{first}/33", f"{first}/-1", first):
            assert not run(d, "network", cidr, expected=1)
            tests += 1
        link = ipv4((169, 254, 23, 3))
        for bad in ("fail", LEASE+" extra", LEASE.replace("eth0", "lo"),
                    LEASE.replace("dhcp", "unknown"), LEASE.replace(ADDRESS, ipv4((198, 51, 100, 1))),
                    LEASE.replace("21", "00"), LEASE.replace("21", "33"),
                    f"eth1 {ipv4((169, 254, 0, 1))} link-local 16", f"eth1 {link} link-local 24"):
            assert not run(d, "lan", lease=bad, expected=1)
            tests += 1
        assert run(d, "lan", lease=f"eth1 {link} link-local 16") == (
            f"eth1 {link} {ipv4((169, 254, 0, 0))}/16\n".encode())
        put(d / "carrier", "0\n")
        assert not run(d, "lan", expected=1)
        put(d / "carrier", "1\n")
        (d / "interface").chmod(0o644)
        assert not run(d, "lan", expected=1)
        (d / "interface").chmod(0o600)
        assert not run(d, "cycle", ADDRESS, lease=LEASE.replace("45", "46"), expected=3)
        output = f"8443 auto {DIGEST}\n".encode()
        assert run(d, "cycle", ADDRESS, trace=trace) == output
        creations = None
        if trace:
            calls = (d / "calls").read_text()
            creations = len(re.findall(r"= [1-9][0-9]*$", calls, re.M))
            assert creations and not re.search(r"= -1 (?!ENOSYS)", calls)
        assert not run(d, "cycle", ADDRESS, expected=75, mutate=True)
        assert (d / "replaced").exists()
        # A new sample must observe both a changed port and a changed digest.
        put(d / "state/observer/auto-port", "9443 eth0\n")
        put(d / "state/observer/server.crt", b"second\n")
        fresh = hashlib.sha256(b"second\n").hexdigest()
        assert run(d, "cycle", ADDRESS) == f"9443 eth0 {fresh}\n".encode()
        put(d / "state/observer/auto-port", "65536 auto\n")
        assert run(d, "cycle", ADDRESS, expected=4) == b'{"error":"legacy_identity"}\n'
        return dict(checks=tests+8, creations=creations, sha256=hashlib.sha256(policy.read_bytes()).hexdigest())


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--busybox", type=Path)
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--trace", action="store_true")
    args = ap.parse_args()
    if not __debug__:
        ap.error("assertions required")
    bb = args.busybox.resolve(strict=True) if args.busybox else None
    data = {"current": exercise(HERE / "web-access-policy.sh", bb, args.trace)}
    if args.reference:
        data["reference"] = exercise(args.reference, bb, args.trace)
        if args.trace:
            data["saved"] = data["reference"]["creations"] - data["current"]["creations"]
    print(json.dumps(data, sort_keys=True))
