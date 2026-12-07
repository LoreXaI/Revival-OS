#!/usr/bin/env python3
"""Verify platform policy I/O with the installed scripts and isolated OS commands."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile


HERE = Path(__file__).resolve().parent
NETWORK_COMMON = HERE.parent.parent.parent / "recovery/firstboot-qualification/network-common"
ADAPTERS = Path("usr/libexec/revival/config/adapters")
BUSYBOX = shutil.which("busybox")
COMMAND = r'''#!/bin/sh
set -eu
case "${0##*/}" in
    hostname)
        if [ "$#" -eq 0 ]; then cat "$FIXTURE/hostname"; exit; fi
        [ ! -e "$FIXTURE/hostname-fails" ] || exit 1
        printf '%s\n' "$1" > "$FIXTURE/hostname"
        ;;
    ls)
        /bin/ls "$@" | "$BUSYBOX" awk '{$3=0; $4=0; print}'
        ;;
    mv)
        [ ! -e "$FIXTURE/persist-fails" ] || exit 1
        exec "$BUSYBOX" mv "$@"
        ;;
    *) exec "$BUSYBOX" "${0##*/}" "$@" ;;
esac
'''


def write(path, content, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    path.chmod(mode)


class Fixture:
    def __init__(self, root):
        self.root = root
        self.state = root / "var/lib/revival-state"
        self.state.mkdir(parents=True)
        (root / "run").mkdir()
        self.env = os.environ | {"FIXTURE": str(root), "BUSYBOX": BUSYBOX}
        subprocess.run(["sh", HERE / "install-platform-config.sh", root], check=True)
        self.retarget("usr/libexec/revival/config/platform.sh")
        write(root / "usr/lib/revival/config-data-policy.sh", (HERE / "data-policy.sh").read_text())
        self.retarget("usr/lib/revival/config-data-policy.sh")
        self.retarget("etc/init.d/S39revival-system-config")
        for name in ("system", "thermal", "energy"):
            write(root / ADAPTERS / name, (HERE / "adapters" / name).read_text(), 0o755)
            self.retarget(ADAPTERS / name)
        write(root / "usr/sbin/revival-state", '#!/bin/sh\n[ ! -e "$FIXTURE/state-fails" ]\n', 0o755)
        write(root / "usr/sbin/revival-storage-health", "#!/bin/sh\nexit 1\n", 0o755)
        write(root / "usr/libexec/revival/thermal/qcontrol-chassis", "#!/bin/sh\nexit 1\n", 0o755)
        write(root / "usr/libexec/revival/thermal/fan-policy.sh",
              (HERE.parent.parent / "thermal-autonomy/stable/fan-policy.sh").read_text())
        write(root / "usr/libexec/revival/thermal/thermal-checkpoint.sh", '''#!/bin/sh
case "$1:$#" in
    --validate-threshold:2) [ "$2" = 65000 ] ;;
    --check-uart:1) [ ! -e "$FIXTURE/uart-fails" ] ;;
    *) exit 1 ;;
esac
''', 0o755)
        write(root / "bin/commande", COMMAND, 0o700)
        for name in ("awk", "cat", "cmp", "cp", "dirname", "head", "hostname", "ls", "mkdir",
                     "mktemp", "mv", "rm", "sha256sum", "sync", "tail", "tr", "wc"):
            (root / "bin" / name).symlink_to("commande")
        write(root / "etc/revival/network-common", NETWORK_COMMON.read_text())
        write(root / "etc/hostname", "revival-default\n", 0o644)
        write(root / "hostname", "revival-default\n")

    def retarget(self, relative):
        path = self.root / relative
        content = path.read_text().replace("PATH=/usr/sbin:/usr/bin:/sbin:/bin", f"PATH={self.root}/bin")
        for name in ("/var/lib/revival-state", "/etc/hostname", "/etc/revival/network-common",
                     "/usr/sbin/revival-state", "/usr/sbin/revival-storage-health",
                     "/usr/lib/revival/config-data-policy.sh", "/run/revival-config-data.",
                     "/usr/libexec/revival/thermal/", "/usr/libexec/revival/config/adapters/system"):
            content = content.replace(name, str(self.root) + name)
        write(path, content, stat.S_IMODE(path.stat().st_mode))

    def run(self, path, *args, payload=None, ok=True):
        result = subprocess.run(["sh", self.root / path, *args], input=payload, text=True,
                                env=self.env, capture_output=True, timeout=5)
        assert (result.returncode == 0) == ok, (result.returncode, result.stdout, result.stderr)
        return result.stdout

    def call(self, domain, action, payload=None, ok=True):
        return self.run(ADAPTERS / domain, action, payload=payload, ok=ok)


def system_config(hostname, server="none", rtc="false"):
    return f"hostname\t{hostname}\nntp_server\t{server}\nrtc_on_boot\t{rtc}\n"


def test_system(f):
    assert f.call("system", "read") == system_config("revival-default")
    write(f.state / "rtc-time", "enable\n")
    write(f.state / "time-server", "192.168.1.2\n")
    assert f.call("system", "read") == system_config("revival-default", "192.168.1.2", "true")
    for invalid in (system_config("invalid value"), system_config("-flag"),
                    system_config("valid", "8.8.8.8"), system_config("valid", "192.168.1.01"),
                    system_config("valid", rtc="1"), system_config("valid", rtc="true\r"),
                    system_config("valid") + "hostname\trevival\n", "hostname\tone\n"):
        f.call("system", "validate", invalid, ok=False)
        f.call("system", "apply", invalid, ok=False)
    assert not (f.state / "system-settings").exists()
    wanted = system_config("revival-nas", "10.0.0.20", "false")
    assert f.call("system", "validate", wanted) == ""
    current = f.call("system", "read").encode()
    f.env["REVIVAL_CONFIG_EXPECTED_NATIVE"] = hashlib.sha256(current).hexdigest()
    write(f.state / "time-server", "192.168.1.3\n")
    f.call("system", "apply", wanted, ok=False)
    assert not (f.state / "system-settings").exists()
    write(f.state / "time-server", "192.168.1.2\n")
    current = f.call("system", "read").encode()
    f.env["REVIVAL_CONFIG_EXPECTED_NATIVE"] = hashlib.sha256(current).hexdigest()
    assert f.call("system", "apply", wanted) == ""
    del f.env["REVIVAL_CONFIG_EXPECTED_NATIVE"]
    native = f.state / "system-settings"
    assert stat.S_IMODE(native.stat().st_mode) == 0o600
    assert native.read_text() == wanted == f.call("system", "read")
    assert (f.root / "etc/hostname").read_text() == "revival-default\n"
    assert (f.state / "time-server").read_text() == "192.168.1.2\n"
    assert f.call("system", "time-server") == "10.0.0.20\n"
    f.call("system", "boot-rtc", ok=False)
    write(f.root / "hostname", "boot-default\n")
    f.run("etc/init.d/S39revival-system-config", "start")
    assert (f.root / "hostname").read_text() == "revival-nas\n"
    for flag in ("hostname-fails", "persist-fails", "state-fails"):
        error = f.root / flag
        error.touch()
        f.call("system", "apply", system_config("would-change", rtc="true"), ok=False)
        assert native.read_text() == wanted and not list(f.state.glob(".system-settings.*"))
        assert (f.root / "hostname").read_text() == "revival-nas\n"
        error.unlink()
    f.call("system", "apply", system_config("new-name", rtc="true"))
    f.call("system", "boot-rtc")
    f.call("system", "time-server", ok=False)
    # Returning to the pre-manager root retains its original one-line values.
    native.unlink()
    assert f.call("system", "read") == system_config("revival-default", "192.168.1.2", "true")
    assert f.call("system", "time-server") == "192.168.1.2\n"
    f.call("system", "boot-rtc")
    native.symlink_to("time-server")
    f.call("system", "read", ok=False)
    f.call("system", "apply", wanted, ok=False)


def test_thermal(f):
    policy = f.state / "chassis-startup"
    curve = f.state / "chassis-fan-thresholds"
    initial = f.call("thermal", "read")
    fingerprint, initial = initial.split("\n", 1)
    assert fingerprint == "@native\t" + hashlib.sha256(b"profile\tfan-only\n").hexdigest()
    f.call("thermal", "validate", initial.replace("fan-only", "quiet"), ok=False)
    new = initial.replace("fan-only", "adaptive")
    f.call("thermal", "apply", new, ok=False)
    write(f.state / "thermal-startup", "65000\n")
    (f.root / "uart-fails").touch()
    f.call("thermal", "apply", new, ok=False)
    (f.root / "uart-fails").unlink()
    f.call("thermal", "apply", new)
    assert policy.read_text() == "adaptive\n" and f.call("thermal", "read").split("\n", 1)[1] == new
    assert not curve.exists()
    assert (f.state / "thermal-startup").read_text() == "65000\n"
    edited = new.replace("low_soc\t35\n", "low_soc\t34\n").replace("full_hdd\t40\n", "full_hdd\t39\n")
    for bad in (edited.replace("low_soc\t34\n", "low_soc\t38\n"),
                edited.replace("full_hdd\t39\n", "full_hdd\t41\n")):
        f.call("thermal", "apply", bad, ok=False)
        assert not curve.exists()
    f.call("thermal", "apply", edited)
    assert curve.read_text() == "34 27 38 30 44 35 50 39\n"
    assert f.call("thermal", "read").split("\n", 1)[1] == edited
    assert (f.state / "thermal-startup").read_text() == "65000\n"
    (f.root / "uart-fails").touch()
    f.call("thermal", "apply", edited.replace("adaptive", "fan-only"))
    assert not policy.exists()
    assert curve.exists()
    write(policy, "adaptive\n", mode=0o644)
    f.call("thermal", "read", ok=False)


def test_energy(f):
    policy = f.state / "storage-standby"
    assert f.call("energy", "read") == "standby\tdefault\n"
    f.call("energy", "apply", "standby\tdefault\n")
    assert not policy.exists()
    sampler = f.root / "usr/sbin/revival-storage-health"
    sampler.chmod(0o644)
    f.call("energy", "apply", "standby\t30\n", ok=False)
    assert not policy.exists()
    sampler.chmod(0o755)
    f.call("energy", "apply", "standby\t30\n")
    assert f.call("energy", "read") == "standby\t30\n"
    assert policy.read_text() == "30\n"
    assert stat.S_IMODE(policy.stat().st_mode) == 0o600
    f.call("energy", "apply", "standby\tdefault\n", ok=False)
    f.call("energy", "apply", "standby\t10\n", ok=False)
    assert policy.read_text() == "30\n"
    f.call("energy", "apply", "standby\toff\n")
    assert policy.read_text() == "off\n"
    assert stat.S_IMODE(policy.stat().st_mode) == 0o600
    f.call("energy", "apply", "standby\t120\n")
    assert f.call("energy", "read") == "standby\t120\n"


if __name__ == "__main__":
    assert BUSYBOX, "BusyBox is required"
    for test in (test_system, test_thermal, test_energy):
        with tempfile.TemporaryDirectory(prefix="revival-platform-config-") as directory:
            fixture = Fixture(Path(directory))
            domain = test.__name__.removeprefix("test_")
            schema = json.loads((HERE / "domains" / f"{domain}.json").read_text())
            current = fixture.call(domain, "read")
            current = "".join(line for line in current.splitlines(keepends=True) if not line.startswith("@native\t"))
            assert [row.split("\t")[0] for row in current.splitlines()] == [field["key"] for field in schema["fields"]]
            fixture.call(domain, "validate", current)
            test(fixture)
        print(f"PASS {test.__name__}")
