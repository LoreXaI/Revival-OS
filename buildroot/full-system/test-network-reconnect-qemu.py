#!/usr/bin/env python3
"""Run from the repository root on Linux with pexpect and the ARM926 release tools.

Use the unmodified root for before-* and a patched release root for the other cases.
Two restricted SLIRP networks emulate a DHCP address change. Their DHCP offers
omit gateway and DNS, so the standard root-owned uplink policy supplies them.
The serial console uses init=/bin/sh. S40, network hooks, state checks, Dropbear
and the native static profile checks run inside the guest. The full boot sequence
and services other than SSH are outside this fixture. Use a disposable machine,
with enough tmpfs space under /dev/shm for the GPT disk and its state image.
Only loopback SSH is forwarded. Keys and packet captures are temporary.
Recorded t is host monotonic time relative to test start, u is guest uptime.
Compare packet timestamps only within the restricted SLIRP DHCP exchange."""

import argparse
import contextlib
import json
import os
import re
import runpy
import shlex
import signal
import socket
import struct
import subprocess
import tempfile
import time
from pathlib import Path

import pexpect

R = runpy.run_path("buildroot/full-system/test-release-qemu.py")
sha = R["sha256"]
t = time.monotonic


def run(*a, **kw):
    return subprocess.run(a, check=True, capture_output=True, **kw).stdout


def fs(p, o):
    return run("debugfs", "-R", o, str(p))


def log(event, **kw):
    r = dict(t=round(t() - start, 4), event=event, **kw)
    print(json.dumps(r), flush=True)
    records.write(json.dumps(r) + "\n")
    records.flush()


def prep(w):
    # Build the official GPT layout around an unchanged p1 and disposable empty p2.
    root = args.root
    log("images", guest=sha(root), kernel=sha(args.kernel), dtb=sha(args.dtb), qemu=sha(args.qemu))
    uuid = fs(root, "cat /etc/revival/state-uuid").decode().strip()
    state = w / "state.ext4"
    run("truncate", "-s", "256M", state)
    run("mkfs.ext4", "-Fq", "-U", uuid, "-E", "root_owner=0:0,root_perms=0700", state)
    R["make_disk"](root, state, w / "disk")
    tree = run(args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb).decode()
    tree = tree.replace("\tchosen {", "\tchosen {\n\t\trng-seed = [" + os.urandom(64).hex(" ") + "];")
    run(args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", w / "seed.dtb", "-", input=tree.encode())
    run("ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", "guest", "-f", w / "id")
    return root


class Trial:
    def __init__(self, w):
        self.w = w
        self.ports = {}
        self.initial = "10.0.2.33" if args.static else "10.0.2.15"
        fwd = ""
        for ip in ["10.0.2.15", "10.0.2.33"]:
            z = self.ports[ip, 2222] = R["free_local_port"]()
            fwd += f",hostfwd=tcp:127.0.0.1:{z}-{ip}:2222"
        cmd = [
            "-M",
            "versatilepb",
            "-cpu",
            "arm926",
            "-m",
            "256",
            "-nographic",
            "-monitor",
            "none",
            "-audio",
            "none",
            "-no-reboot",
            "-kernel",
            str(args.kernel),
            "-dtb",
            str(w / "seed.dtb"),
            "-drive",
            f"file={w}/disk,if=scsi,format=raw",
            "-append",
            "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1 quiet",
            "-qmp",
            f"unix:{w}/qmp,server=on,wait=off",
            "-netdev",
            "user,id=lan,restrict=on" + fwd,
            "-device",
            "rtl8139,netdev=lan,romfile=,id=nic0",
            "-object",
            f"filter-dump,id=pcap,netdev=lan,file={w}/pcap",
        ]
        # Alternate isolated DHCP servers without dropping the PCI device.
        if args.hub:
            cmd = cmd[: cmd.index("-netdev")]
            cmd += [
                "-netdev",
                "hubport,id=card,hubid=1",
                "-device",
                "rtl8139,netdev=card,romfile=,id=nic0",
                "-object",
                f"filter-dump,id=pcap,netdev=card,file={w}/pcap",
            ]
            for lan, ip in [("old", "10.0.2.15"), ("new", "10.0.2.33")]:
                cmd += [
                    "-netdev",
                    f"user,id={lan},restrict=on,dhcpstart={ip},hostfwd=tcp:127.0.0.1:{self.ports[ip, 2222]}-{ip}:2222",
                    "-netdev",
                    f"hubport,id=wire{lan},hubid=1,netdev={lan}",
                ]
        if args.dual:
            cmd += [
                "-netdev",
                "user,id=aux,restrict=on,net=10.4.0.0/24",
                "-device",
                "rtl8139,netdev=aux,romfile=,id=nic1",
            ]
        if args.qemu_data:
            cmd[:0] = ["-L", str(args.qemu_data)]
        self.g = pexpect.spawn(
            str(args.qemu),
            cmd,
            encoding="utf-8",
            codec_errors="replace",
            timeout=30,
            env=dict(os.environ, TMPDIR=str(w)),
            echo=False,
        )
        self.g.delaybeforesend = 0.005

    def connect(self):
        self.g.expect(r"# $")
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(4)
        self.s.connect(str(self.w / "qmp"))
        self.f = self.s.makefile("rb")
        assert "QMP" in json.loads(self.f.readline())
        self.q("qmp_capabilities")

    def q(self, execute, **args):
        self.s.sendall((json.dumps({"execute": execute, "arguments": args}) + "\n").encode())
        while True:
            data = json.loads(self.f.readline())
            if "event" in data:
                continue
            assert "return" in data, data
            return data["return"]

    def link(self, on):
        self.q("set_link", name="nic0", up=on)
        log("qmp", carrier=on)

    def sh(self, cmd, check=True):
        self.g.sendline(cmd + "; printf '\\n__done_%s__\\n' $?")
        self.g.expect(r"\r*\n__done_(\d+)__\r*\n")
        out = self.g.before.replace("\r", "").strip()
        rc = int(self.g.match.group(1))
        if check and rc:
            raise RuntimeError(f"serial setup or verification failed, rc {rc}")
        return out

    def setup(self):
        w = self.w
        self.sh(
            'export PATH=/usr/sbin:/usr/bin:/sbin:/bin PS1="" ; mount -t proc proc /proc && mkdir -p /dev/pts /dev/shm && mount -a && mkdir -p /run/lock/subsys && /usr/sbin/revival-state start && /usr/sbin/revival-state require'
        )
        pub = (w / "id.pub").read_text().strip()
        self.sh(
            'umask 077; printf "%s\\n" '
            + shlex.quote(pub)
            + " >/run/ak && mount -o bind /run/ak /root/.ssh/authorized_keys && dropbearkey -t ed25519 -f /run/hk >/dev/null 2>&1 && mount -o bind /run/hk /etc/dropbear/host_key"
        )
        raw = self.sh("dropbearkey -y -f /run/hk | grep '^ssh-'")
        key = next(x for x in raw.splitlines() if x.startswith("ssh-"))
        (w / "known").write_text("qemu-test " + key + "\n")
        log(
            "guest",
            details=self.sh(
                "busybox | head -1; uname -r; ls /sys/class/net; readlink /sys/class/net/eth0/device/driver; cat /etc/revival/release"
            ).splitlines()[-5:],
        )
        self.sh("echo '10.0.2.2 10.0.2.3' > /var/lib/revival-state/network-uplink")
        if args.static:
            self.sh("date -u -s '2026-12-26 10:00:00' && /etc/init.d/S36revival-accounts start")
            self.sh(
                "s=/var/lib/revival-state/observer; mkdir -m700 $s && /usr/libexec/revival-observer/web-certificate auto-create $s 10.0.2.33 revival && /usr/sbin/revival-accounts --initial-web-admin >/dev/null && /usr/sbin/revival-accounts --published >/dev/null && echo 8443 > $s/auto-port"
            )
            self.sh("/usr/libexec/revival/network-change check eth0 10.0.2.33 24 10.0.2.2 10.0.2.3 native")
            self.sh(
                "echo 'eth0 10.0.2.33 24 10.0.2.2 10.0.2.3 0123456789abcdef0123456789abcdef native' >/var/lib/revival-state/network-static"
            )
        if args.conflict:
            assert args.static
            self.sh(
                "/usr/libexec/revival/network-change check eth0 10.0.2.2 24 - - native && echo 'eth0 10.0.2.2 24 - - 0123456789abcdef0123456789abcdef native' >/var/lib/revival-state/network-static"
            )
            self.initial = "10.0.2.15"
        if args.dual:
            self.sh(
                "ip link set eth1 up && ip addr add 10.4.0.22/24 dev eth1 && ip route add 172.22.0.0/16 via 10.4.0.2 dev eth1"
            )
        if args.hub:
            self.q("set_link", name="new", up=False)
            if args.late_dhcp:
                self.q("set_link", name="old", up=False)
            log("no-DHCP" if args.late_dhcp else "DHCP-A")
        if args.cold:
            self.link(False)
        self.sh(
            r"""snap() { read u x </proc/uptime; read c </sys/class/net/eth0/carrier; read f </sys/class/net/eth0/flags; read p </run/revival-network.pid 2>/dev/null; kill -0 "$p" 2>/dev/null && a=1 || a=0; echo "@S $u $c $f $a"; read cc </sys/class/net/eth0/carrier_changes; echo "cc=$cc owner_pid=$p"; ip -o -4 addr show; ip -4 route; cat /run/interface /tmp/resolv.conf 2>/dev/null; echo "dh=$(cat /run/udhcpc.pid 2>/dev/null) ll=$(pidof zcip)"; awk '$4=="0A" {print "listen " $2}' /proc/net/tcp; echo "@E"; }"""
        )
        self.sh("cp /var/lib/revival-state/network-uplink /run/up0")
        if args.static:
            self.sh("cp /var/lib/revival-state/network-static /run/st0")
        self.sh("/etc/init.d/S40revival-network start")
        self.sh(
            'for i in 1 2 3 4 5; do test -n "$(cat /sys/class/net/eth0/carrier 2>/dev/null)" && break; sleep 1; done'
        )

    def snap(self):
        z = self.sh("snap")
        h = re.search(r"@S ([0-9.]+) ([01]) (0x[0-9a-f]+) ([01])\n(.*?)@E", z, re.DOTALL)
        if not h:
            raise RuntimeError(z[-500:])
        u, c, f, a, rows = h.groups()
        assert int(f, 16) & 1
        data = {
            "u": float(u),
            "carrier": int(c),
            "admin": 1,
            "owner": int(a),
            "state": rows.strip().splitlines(),
        }
        if args.dual:
            assert (
                "10.4.0.22/24" in rows
                and "172.22.0.0/16 via 10.4.0.2 dev eth1" in rows
                and "eth1 10.4.0." not in rows
            )
        log("state", **data)
        return data, rows

    def wait(self, up, valid=None, deadline=14):
        stop = t() + deadline
        while t() < stop:
            r, s = self.snap()
            if r["carrier"] == int(up) and (valid is None or valid(r, s)):
                return r, s
            time.sleep(0.28)
        raise TimeoutError("no convergence")

    def ssh(self, ip):
        cmd = [
            "ssh",
            "-T",
            "-F",
            "/dev/null",
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "ConnectTimeout=3",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            "HostKeyAlias=qemu-test",
            "-o",
            f"UserKnownHostsFile={self.w}/known",
            "-i",
            str(self.w / "id"),
            "-p",
            str(self.ports[ip, 2222]),
            "root@127.0.0.1",
            "id -u && cat /run/interface",
        ]
        begin = t()
        o = subprocess.run(cmd, capture_output=True, timeout=6, check=False)
        success = o.returncode == 0 and o.stdout.startswith(b"0\n") and ip.encode() in o.stdout
        log("ssh", ip=ip, ok=success, seconds=round(t() - begin, 4))
        return success

    def counters(self, name):
        output = self.sh(
            "read pp </run/revival-network.pid; echo -n stats:; awk '/^processes / {print $2}' /proc/stat; awk '{print $14,$15,$22}' /proc/$pp/stat; ls /proc/$pp/fd|wc -w; cat /proc/$pp/task/$pp/children 2>/dev/null || :"
        )
        log("counters", name=name, rows=output.rsplit("stats:", 1)[-1].splitlines())

    def ready(self):
        ip = self.initial
        self.wait(
            True,
            lambda r, s: (
                r["owner"] == 1 and "inet " + ip + "/" in s and "default via 10.0.2.2" in s and ":08AE" in s
            ),
        )
        assert self.ssh(ip)
        self.sh(
            "test -r /tmp/resolv.conf && grep -q '^nameserver 10.0.2.3$' /tmp/resolv.conf && cmp /var/lib/revival-state/network-uplink /run/up0"
        )
        if args.static and not args.conflict:
            self.sh("cmp /var/lib/revival-state/network-static /run/st0 && test ! -f /run/udhcpc.pid")
        else:
            self.sh('read upid </run/udhcpc.pid && kill -0 "$upid"')
        log("policy-and-client-pass")
        self.counters("active")

    def case(self):
        self.connect()
        self.setup()
        if args.cold:
            self.wait(False)
            self.counters("idle-start")
            time.sleep(8)
            self.counters("idle-end")
            self.snap()
            self.link(True)
        if args.case == "link-local":
            # Two DHCP attempts (<= 9 s each), zcip (<= 20 s), service startup.
            def link_local(r, s):
                return (
                    "inet 169.254." in s
                    and " link-local" in s
                    and ":08AE" in s
                    and "default via" not in s
                    and r["owner"] == 1
                )

            _, before = self.wait(True, link_local, deadline=45)
            self.q("set_link", name="old", up=True)
            log("DHCP-return-during-zcip")
            time.sleep(8)
            row, after = self.snap()
            assert row["carrier"] == 1 and link_local(row, after)
            assert before.splitlines()[0] == after.splitlines()[0]
            log("link-local-stable")
        elif args.late_dhcp:
            self.wait(True)
            time.sleep(7)
            r, s = self.snap()
            assert "eth0 10.0." not in s and r["owner"] == 1
            self.q("set_link", name="old", up=True)
            log("DHCP-A-available")
        if args.case != "link-local":
            self.ready()
        if args.conflict:
            self.sh(
                "test -f /run/revival-network-static-failed && cmp /var/lib/revival-state/network-static /run/st0"
            )
            log("conflict-fallback")
            return
        self.link(False)
        self.wait(False)
        time.sleep(args.delay)
        self.snap()
        if args.hub and args.case != "link-local":
            self.q("set_link", name="old", up=False)
            self.q("set_link", name="new", up=True)
            self.initial = "10.0.2.33"
            log("DHCP-B")
        self.link(True)
        self.wait(True)
        if args.case.startswith("before-"):
            time.sleep(4)
            r, s = self.snap()
            assert r["carrier"] and "inet " + self.initial + "/" not in s and not self.ssh(self.initial)
            if args.static:
                assert "eth0 10.0.2.15 dhcp" in s and self.ssh("10.0.2.15")
            else:
                assert not r["owner"] and ":08AE" not in s
            log("reproduced")
        else:
            self.ready()
            log("recovered")
            if args.extras:
                self.exercise()

    def exercise(self):
        self.link(False)
        self.wait(False)
        self.link(True)
        self.wait(True, lambda r, s: "inet " + self.initial + "/" not in s and ":08AE" not in s, deadline=6)
        self.ready()
        log("rapid-recovered")
        if not args.static:
            self.sh('read id </run/udhcpc.pid && kill -TERM "$id"')
            log("client-term")
            self.wait(
                True, lambda r, s: "inet " + self.initial + "/" not in s and ":08AE" not in s, deadline=6
            )
            self.ready()
            log("client-death-recovered")
        self.link(False)
        self.wait(False, lambda r, s: "inet " + self.initial + "/" not in s and ":08AE" not in s, deadline=6)
        self.sh("/etc/init.d/S40revival-network stop")
        log("intentional-stop")
        self.link(True)
        time.sleep(6)
        r, s = self.snap()
        assert r["carrier"] and not r["owner"] and "inet " + self.initial + "/" not in s and ":08AE" not in s
        log("explicit-start")
        self.sh("/etc/init.d/S40revival-network start")
        self.ready()
        log("restart-pass")

    def close(self):
        if self.g.isalive():
            with contextlib.suppress(Exception):
                self.q("quit")
        self.g.close(force=True)
        for x in ("f", "s"):
            if hasattr(self, x):
                getattr(self, x).close()


def dhcp(path, log):
    observations = []
    arp_conflict = []
    with path.open("rb") as f:
        header = f.read(24)
        assert header[:4].hex() == "d4c3b2a1"
        while h := f.read(16):
            sec, us, n, _ = struct.unpack("<4I", h)
            b = f.read(n)
            if args.conflict and b[12:14] == bytes.fromhex("0806") and len(b) >= 42:
                if b[20:22] == bytes.fromhex("0001") and b[38:42] == socket.inet_aton("10.0.2.2"):
                    arp_conflict.append("probe")
                if b[20:22] == bytes.fromhex("0002") and b[28:32] == socket.inet_aton("10.0.2.2"):
                    arp_conflict.append("response")
            if len(b) < 284 or b[12:14] != bytes.fromhex("0800") or b[23] != 17:
                continue
            ofs = 14 + (b[14] & 15) * 4
            if struct.unpack("!HH", b[ofs : ofs + 4]) not in [(67, 68), (68, 67)]:
                continue
            pos = ofs + 8 + 240
            options = {}
            while pos < len(b):
                typ = b[pos]
                pos += 1
                if typ == 0:
                    continue
                if typ == 255:
                    break
                size = b[pos]
                pos += 1
                options[typ] = b[pos : pos + size]
                pos += size
            observations.append(
                {
                    "vm_us": sec * 1000000 + us,
                    "kind": options[53][0],
                    "router": 3 in options,
                    "dns": 6 in options,
                    "lease": int.from_bytes(options.get(51, b""), "big"),
                }
            )
    if args.conflict:
        log("conflict", arp=arp_conflict)
        assert arp_conflict[:2] == ["probe", "response"]
    if args.case == "link-local":
        assert [o["kind"] for o in observations][:6] == [1] * 6
        assert sum(o["kind"] == 5 for o in observations) == 1
    if args.case == "static":
        assert not observations
    if args.case == "dhcp":
        assert sum(o["kind"] == 5 for o in observations) >= 5
    log("dhcp-wire", events=observations)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run this regression with assertions enabled")
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "kernel", "dtb", "dtc", "qemu", "output"):
        p.add_argument("--" + name, required=True, type=Path)
    p.add_argument("--qemu-data", type=Path)
    p.add_argument(
        "--case",
        choices=("before-dhcp", "before-static", "static", "dhcp", "conflict", "unavailable", "link-local"),
        required=True,
    )
    args = p.parse_args()
    args.static = args.case in ("before-static", "static", "conflict")
    args.conflict = args.case == "conflict"
    args.hub = args.case in ("dhcp", "unavailable", "link-local")
    args.late_dhcp = args.case in ("unavailable", "link-local")
    args.delay = 22 if args.case == "unavailable" else 3
    args.cold = args.dual = args.extras = args.case in ("dhcp", "static")
    os.umask(0o077)
    start = t()
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    with (
        tempfile.TemporaryDirectory(prefix="guestnet.", dir="/dev/shm") as tmp,
        args.output.open("x") as records,
    ):
        w = Path(tmp)
        os.environ["TMPDIR"] = tmp
        root = prep(w)
        vm = Trial(w)
        try:
            vm.case()
        finally:
            vm.close()
        dhcp(w / "pcap", log)
        R["check_root"](root, w / "disk")
        log("close")
