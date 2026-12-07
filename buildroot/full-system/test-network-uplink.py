#!/usr/bin/env python3
"""Exercise the installed Buildroot network entry point without touching host networking."""

import os
from pathlib import Path
import shutil
import signal
import subprocess
import tempfile
import time


HERE = Path(__file__).resolve().parent
BUSYBOX = shutil.which("busybox")
COMMANDS = r'''#!/bin/sh
set -eu
root=$REVIVAL_FIXTURE_ROOT
printf '%s\n' "$*" >> "$root/calls"
case "$1" in
    ip)
        case "$4" in
            show) [ ! -e "$root/routes" ] || cat "$root/routes" ;;
            add)
                [ ! -e "$root/fail-route" ] && [ ! -e "$root/routes" ] || exit 1
                printf 'default via %s dev %s metric %s\n' "$7" "$9" "${13}" > "$root/routes"
                ;;
            del)
                [ ! -e "$root/fail-delete" ] && [ -e "$root/routes" ] || exit 1
                rm "$root/routes"
                ;;
            *) exit 2 ;;
        esac
        ;;
    ifconfig|timeout) ;;
    udhcpc)
        while [ "$#" -gt 0 ]; do
            case "$1" in
                -i) interface=$2; shift ;;
                -s) event=$2; shift ;;
            esac
            shift
        done
        export interface ip=192.168.60.10 subnet=255.255.255.0
        "$root/bin/busybox" sh "$event" deconfig
        "$root/bin/busybox" sh "$event" bound
        exec /usr/bin/sleep 30
        ;;
    ls)
        # Simulate target root ownership for the calling user. Keep the real mode bits.
        shift
        /bin/ls "$@" | awk '{$3=0; $4=0; print}'
        ;;
    *) exec "$FIXTURE_BUSYBOX" "$@" ;;
esac
'''
REQUIRE = r'''#!/bin/sh
[ "$1" = require ] && [ -e "$REVIVAL_FIXTURE_ROOT/state-ok" ] || exit 1
case "$PATH" in /usr/sbin:/usr/bin:*) exit 0 ;; *) exit 1 ;; esac
'''
DROPBEAR = r'''#!/bin/sh
echo started >"$REVIVAL_FIXTURE_ROOT/dropbear-started"
exec /usr/bin/sleep 30
'''
GATEWAY = "192.168.60.1"
DNS = "192.168.60.53"
ROUTE = "ip -4 route add default via 192.168.60.1 dev eth0 proto 240 metric 4260"


def write(path, content, mode=0o600):
    path.write_text(content)
    path.chmod(mode)


class Fixture:
    def __init__(self, root):
        self.root = root
        self.policy = root / "var/lib/revival-state/network-uplink"
        self.resolver = root / "etc/resolv.conf"
        self.event = root / "etc/revival/network-event"
        self.interface = root / "run/interface"
        self.env = os.environ | {
            "REVIVAL_FIXTURE_ROOT": str(root), "FIXTURE_BUSYBOX": BUSYBOX,
            "REVIVAL_NETWORK_INTERFACE": "eth0", "REVIVAL_NETWORK_PROTOCOL": "dhcp",
            "interface": "eth0", "ip": "192.168.60.10", "subnet": "255.255.255.0",
            "router": "192.168.60.254", "dns": "192.168.60.253",
        }
        subprocess.run(["sh", HERE / "install-network.sh", root], check=True)
        for name in ("bin", "run", "tmp", "dev", "sys/class/net/eth0", "etc/dropbear",
                     "root/.ssh", "usr/sbin", "var/lib/revival-state"):
            (root / name).mkdir(parents=True)
        write(root / "bin/busybox", COMMANDS, 0o700)
        write(root / "sbin/dropbear", DROPBEAR, 0o700)
        write(root / "usr/sbin/revival-state", REQUIRE, 0o700)
        write(root / "etc/dropbear/host_key", "fixture\n")
        write(root / "root/.ssh/authorized_keys", "fixture\n")
        write(root / "sys/class/net/eth0/carrier", "1\n")
        write(root / "sys/class/net/eth0/operstate", "up\n")
        write(root / "sys/class/net/eth0/address", "02:00:00:00:00:01\n")
        (root / "dev/random").symlink_to("/dev/random")
        (root / "dev/null").symlink_to("/dev/null")
        self.resolver.symlink_to("../tmp/resolv.conf")
        (root / "state-ok").touch()

    def call(self, event, **overrides):
        return subprocess.run([BUSYBOX, "sh", self.event, event], env=self.env | overrides,
                              check=True, capture_output=True, text=True, timeout=5)

    def log(self):
        return (self.root / "calls").read_text()

    def assert_lan_only(self):
        assert self.interface.read_text() == "eth0 192.168.60.10 dhcp\n"
        assert not self.resolver.exists()
        assert "ip -4 route add" not in self.log()


def test_events(f):
    write(f.policy, "off\n")
    f.call("bound")
    f.assert_lan_only()
    assert "ip -4 route" not in f.log()

    f.call("bound", REVIVAL_NETWORK_PROTOCOL="link-local")
    assert "ip -4 route" not in f.log()
    invalid_policies = (
        ("192.168.61.1 192.168.60.53\n", 0o600),
        ("192.168.60.10 192.168.60.53\n", 0o600),
        ("192.168.60.255 192.168.60.53\n", 0o600),
        ("192.168.60.1 224.0.0.1\n", 0o600),
        (f"{GATEWAY} {DNS}\n# additional line\n", 0o600),
        (f"{GATEWAY} {DNS}\n", 0o644),
    )
    for policy, mode in invalid_policies:
        write(f.policy, policy, mode)
        f.call("renew")
        f.assert_lan_only()

    write(f.policy, f"{GATEWAY} {DNS}\n")
    f.call("config", REVIVAL_NETWORK_PROTOCOL="link-local", ip="169.254.60.10")
    assert f.interface.read_text() == "eth0 169.254.60.10 link-local\n"
    assert "ip -4 route" not in f.log()
    (f.root / "state-ok").unlink()
    f.call("renew")
    f.assert_lan_only()
    (f.root / "state-ok").touch()

    write(f.root / "tmp/resolv.conf", "nameserver 192.168.60.253\n")
    f.call("renew")
    assert f.resolver.read_text() == "nameserver 192.168.60.253\n"
    assert "ip -4 route add" not in f.log()
    (f.root / "tmp/resolv.conf").unlink()

    write(f.root / "routes", "default via 192.168.60.254 dev eth0 metric 77\n")
    f.call("renew")
    f.assert_lan_only()
    assert (f.root / "routes").read_text().endswith("metric 77\n")
    assert "ip -4 route del" not in f.log()
    write(f.root / "routes", "blackhole default metric 77\n")
    f.call("renew")
    f.assert_lan_only()
    assert (f.root / "routes").read_text() == "blackhole default metric 77\n"
    (f.root / "routes").unlink()

    (f.root / "fail-route").touch()
    f.call("renew")
    assert not f.resolver.exists() and not (f.root / "run/revival-uplink").exists()
    assert f.interface.exists()
    (f.root / "fail-route").unlink()

    f.call("renew")
    assert ROUTE in f.log() and "default via 192.168.60.1" in (f.root / "routes").read_text()
    assert f.resolver.read_text() == f"nameserver {DNS}\n"
    additions = f.log().count(ROUTE)
    (f.root / "fail-delete").touch()
    f.call("renew")
    assert f.interface.exists() and not f.resolver.exists()
    assert f.log().count(ROUTE) == additions and (f.root / "run/revival-uplink").exists()
    (f.root / "fail-delete").unlink()
    write(f.policy, f"{GATEWAY} 192.168.60.54\n")
    f.call("renew", ip="192.168.60.11")
    assert f.interface.read_text() == "eth0 192.168.60.11 dhcp\n"
    assert f.resolver.read_text() == "nameserver 192.168.60.54\n"

    f.call("deconfig")
    assert not f.interface.exists() and not f.resolver.exists() and not (f.root / "routes").exists()
    f.call("bound")
    (f.root / "routes").unlink()  # The kernel removed the default on link loss first.
    f.call("nak")
    assert not (f.root / "run/revival-uplink").exists()
    f.call("bound")
    write(f.policy, "off\n")
    f.call("renew")
    assert f.interface.exists() and not f.resolver.exists() and not (f.root / "routes").exists()


def test_dhcp_defaults(f):
    f.call("bound", router="192.168.61.1 192.168.60.254",
           dns="224.0.0.1 192.168.60.53 192.168.60.53 1.1.1.1 9.9.9.9 8.8.8.8")
    assert f.interface.read_text() == "eth0 192.168.60.10 dhcp\n"
    assert (f.root / "routes").read_text().startswith("default via 192.168.60.254")
    assert f.resolver.read_text() == "nameserver 192.168.60.53\nnameserver 1.1.1.1\nnameserver 9.9.9.9\n"

    write(f.policy, "dhcp\n")
    f.call("renew", ip="192.168.72.15", router="192.168.72.1", dns="")
    assert f.interface.read_text() == "eth0 192.168.72.15 dhcp\n"
    assert (f.root / "routes").read_text().startswith("default via 192.168.72.1")
    assert not f.resolver.exists()

    f.call("renew", router="", dns="192.168.60.53")
    assert not (f.root / "routes").exists()
    assert f.resolver.read_text() == "nameserver 192.168.60.53\n"
    f.call("deconfig")
    assert not f.resolver.exists() and not (f.root / "routes").exists()


def test_boot_without_ssh_credentials(f):
    (f.root / "root/.ssh/authorized_keys").unlink()
    (f.root / "etc/dropbear/host_key").unlink()
    rescue = subprocess.run([BUSYBOX, "sh", f.root / "sbin/firstboot-network"], env=f.env,
                            capture_output=True, text=True, timeout=5)
    assert rescue.returncode == 1 and "credentials-unprovisioned" in rescue.stdout
    with subprocess.Popen([BUSYBOX, "sh", f.event, "supervise"], env=f.env, start_new_session=True,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not f.interface.exists() and process.poll() is None:
                time.sleep(0.02)
            assert f.interface.read_text() == "eth0 192.168.60.10 dhcp\n"
            assert not (f.root / "dropbear-started").exists()
            process.terminate()
            process.wait(timeout=5)
            assert not f.interface.exists()
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)


def test_supervisor(f):
    init = f.root / "etc/init.d/S40revival-network"
    assert "sh /etc/revival/network-event supervise" in init.read_text()
    write(f.policy, f"{GATEWAY} {DNS}\n")
    # The persisted static provider is evaluated first. A failed start must
    # reach the unchanged DHCP supervisor with the legacy uplink policy.
    helper = f.root / "usr/libexec/revival/network-native"
    write(helper.with_name("network-change"), "#!/bin/sh\nexit 0\n", 0o700)
    write(helper, '#!/bin/sh\nprintf "%s\\n" "static $1" >>"$REVIVAL_FIXTURE_ROOT/calls"\nexit 1\n', 0o700)
    write(f.policy.with_name("network-static"), "fixture\n")
    with subprocess.Popen([BUSYBOX, "sh", f.event, "supervise"], env=f.env, start_new_session=True,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        try:
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and not f.resolver.exists() and process.poll() is None:
                time.sleep(0.02)
            assert f.resolver.read_text() == f"nameserver {DNS}\n"
            assert f.log().index("static boot") < f.log().index("udhcpc")
            process.terminate()
            process.wait(timeout=5)
            assert not f.resolver.exists() and not f.interface.exists()
            assert not (f.root / "routes").exists()
        finally:
            if process.poll() is None:
                os.killpg(process.pid, signal.SIGKILL)


if __name__ == "__main__":
    assert BUSYBOX, "BusyBox is required"
    for test in (test_events, test_dhcp_defaults, test_boot_without_ssh_credentials, test_supervisor):
        with tempfile.TemporaryDirectory(prefix="revival-network-uplink-") as directory:
            test(Fixture(Path(directory)))
        print(f"PASS {test.__name__}")
