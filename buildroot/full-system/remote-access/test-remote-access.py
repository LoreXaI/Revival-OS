#!/usr/bin/env python3
"""Exercise the backend against loopback listeners and a simulated power controller."""

import json
import os
import pathlib
import socket
import subprocess
import tempfile
import time
import unittest

HERE = pathlib.Path(__file__).resolve().parent
JANSSON = pathlib.Path(os.environ.get(
    "REVIVAL_JANSSON_HOST", HERE.parents[2] / "out/revival-admin/jansson-host"))
BOOT = "ea973c32-2f8d-4130-a98a-53683d62776a"


def compile_fixture(name, destination, **macros):
    args = ["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
            f"-I{JANSSON / 'include'}", f"-DCONTROL_UID={os.getuid()}"]
    for key, value in macros.items():
        args.append(f"-D{key}={json.dumps(str(value)) if not isinstance(value, int) else value}")
    subprocess.run([*args, HERE / f"{name}.c", JANSSON / "lib/libjansson.a",
                    "-o", destination], check=True)


def tool(binary, action, body=None, *arguments):
    completed = subprocess.run([binary, action, *arguments],
                               input="" if body is None else json.dumps(body), text=True,
                               capture_output=True, check=False, timeout=10)
    return completed.returncode, json.loads(completed.stdout)


def eventually(function, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if function():
            return True
        time.sleep(0.1)
    return False


def port_open(port):
    with socket.socket() as client:
        return client.connect_ex(("127.0.0.1", port)) == 0


def free_port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


def fixture_dropbear(root):
    dropbear = root / "dropbear"
    dropbear.write_text(
        "#!/usr/bin/python3\n"
        "import signal, socket, sys\n"
        "args=sys.argv\n"
        'address, port=args[args.index("-p")+1].split(":")\n'
        "listener=socket.socket()\n"
        "listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n"
        "listener.bind((address,int(port)))\n"
        "listener.listen()\n"
        "signal.pause()\n")
    dropbear.chmod(0o700)
    return dropbear


class Backend(unittest.TestCase):
    def test_power_ack_conflict_and_result(self):
        with tempfile.TemporaryDirectory(prefix="rvp-") as directory:
            root = pathlib.Path(directory)
            boot = root / "boot"
            boot.write_text(BOOT + "\n")
            native = root / "power-native"
            phase = root / "phase"
            capability = root / "capability"
            native.write_text(
                "#!/bin/sh\n"
                f"phase={phase}\n"
                'if [ "$1" = status ]; then\n'
                '  if [ -f "$phase" ]; then cat "$phase"; else echo "REVIVAL_POWER phase=idle"; fi\n'
                'elif [ "$1" = can-poweroff ]; then\n'
                f'  test -f "{capability}"\n'
                'else\n'
                '  sleep 1\n'
                '  echo "REVIVAL_POWER phase=safe-poweroff step=verified mode=$1" > "$phase"\n'
                'fi\n')
            native.chmod(0o700)
            output = root / "power"
            compile_fixture("power-action", output, RUN=root, BOOT_ID=boot, ORDERLY_POWER=native, POWER_DELAY=1)
            self.assertEqual(tool(output, "status")[1]["phase"], "idle")
            direct = {"boot": BOOT, "confirmation": "poweroff"}
            self.assertEqual(tool(output, "poweroff", direct)[0], 4)
            self.assertFalse(phase.exists())
            self.assertEqual(tool(output, "prepare", {"boot": "old", "confirmation": "prepare"})[0], 2)
            payload = {"boot": BOOT, "confirmation": "prepare"}
            (root / "revival-network-edit").mkdir()
            pending = root / "revival-network-edit/pending"
            pending.touch()
            self.assertEqual(tool(output, "prepare", payload)[0], 3)
            pending.unlink()
            self.assertEqual(tool(output, "prepare", payload), (0, {"accepted": True, "boot": BOOT, "action": "prepare"}))
            self.assertEqual(tool(output, "status")[1]["phase"], "queued")
            self.assertEqual(tool(output, "prepare", payload)[0], 3)
            self.assertTrue(eventually(lambda: phase.exists()))
            result = tool(output, "status")[1]
            self.assertEqual(result["phase"], "safe-poweroff")
            self.assertEqual(result["step"], "verified")
            self.assertFalse(result["capabilities"]["poweroff"])
            capability.touch()
            self.assertTrue(tool(output, "status")[1]["capabilities"]["poweroff"])
            self.assertEqual(tool(output, "poweroff", {"boot": "old", "confirmation": "poweroff"})[0], 2)
            self.assertEqual(tool(output, "poweroff", payload)[0], 2)
            pending.touch()
            self.assertEqual(tool(output, "poweroff", direct)[0], 3)
            pending.unlink()
            self.assertEqual(tool(output, "poweroff", direct),
                             (0, {"accepted": True, "boot": BOOT, "action": "poweroff"}))
            self.assertEqual(tool(output, "status")[1]["phase"], "queued")
            self.assertEqual(tool(output, "reboot", {"boot": BOOT, "confirmation": "reboot"})[0], 3)
            self.assertTrue(eventually(lambda: "mode=poweroff" in phase.read_text()))
            self.assertTrue(eventually(lambda: tool(output, "status")[1]["phase"] == "safe-poweroff"))

    def test_ssh_port_survives_rollback_and_commits_from_candidate(self):
        with tempfile.TemporaryDirectory(prefix="rvs-") as directory:
            root = pathlib.Path(directory)
            run = root / "run"
            run.mkdir()
            state = root / "state"
            state.mkdir()
            require = root / "require"
            require.write_text("#!/bin/sh\nexit 0\n")
            require.chmod(0o700)
            dropbear = fixture_dropbear(root)
            sftp = root / "sftp-server"
            sftp.mkdir()
            original = free_port()
            policy = state / "remote-ssh.json"
            policy.write_text(json.dumps({"enabled": True, "port": original, "revision": "f" * 64}))
            policy.chmod(0o600)
            output = root / "remote"
            compile_fixture("remote-access", output, RUN=run, STATE=state, REQUIRE=require,
                            DROPBEAR=dropbear, SFTP_SERVER=sftp, TRIAL_SECONDS=5)
            def status():
                return tool(output, "status")[1]
            daemon = subprocess.Popen([output, "supervise", "127.0.0.1"])
            try:
                self.assertTrue(eventually(lambda: status().get("ssh", {}).get("active")))
                self.assertEqual(status()["ssh"]["active_port"], original)
                self.assertFalse(status()["sftp"]["supported"])
                sftp.rmdir()
                sftp.write_text("#!/bin/sh\nexit 0\n")
                sftp.chmod(0o700)
                self.assertEqual(status()["sftp"], {
                    "supported": True, "enabled": True, "active": True, "address": "127.0.0.1",
                    "hostname": socket.gethostname(), "port": original, "active_port": original,
                    "trial_active_port": 0, "authentication": "key", "shared_ssh_listener": True,
                    "isolated_accounts_supported": False,
                })
                reserved = {"revision": "f" * 64, "enabled": True, "port": 8443}
                self.assertEqual(tool(output, "trial", reserved)[0], 2)
                telnet = subprocess.run([output, "telnet-configure", "true", "8443"], check=False, timeout=10)
                self.assertEqual(telnet.returncode, 2)
                if socket.has_ipv6:
                    with socket.socket(socket.AF_INET6) as peer:
                        peer.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                        peer.bind(("::ffff:127.0.0.1", 0))
                        peer.listen()
                        conflict = reserved | {"port": peer.getsockname()[1]}
                        code, message = tool(output, "trial", conflict)
                        self.assertEqual((code, message["error"]), (3, "port"))
                candidate = free_port()
                request = {"revision": "f" * 64, "enabled": True, "port": candidate}
                code, response = tool(output, "trial", request)
                self.assertEqual(code, 0, response)
                self.assertEqual(response["sftp"]["trial_active_port"], candidate)
                self.assertEqual(response["sftp"]["active_port"], original)
                token = response["trial"]["token"]
                self.assertEqual(tool(output, "confirm", {"token": token})[0], 3)
                self.assertEqual(tool(output, "confirm", None, "from-ssh", str(original))[0], 3)
                self.assertTrue(eventually(lambda: status()["trial"] is None and not port_open(candidate)))
                self.assertEqual(status()["ssh"]["active_port"], original)
                self.assertEqual(status()["sftp"]["active_port"], original)
                self.assertEqual(status()["sftp"]["trial_active_port"], 0)
                self.assertEqual(json.loads(policy.read_text())["port"], original)

                code, response = tool(output, "trial", request)
                self.assertEqual(code, 0, response)
                self.assertEqual(tool(output, "confirm", None, "from-ssh", str(candidate))[0], 0)
                self.assertTrue(eventually(lambda: status()["ssh"]["active_port"] == candidate))
                self.assertEqual(status()["sftp"]["active_port"], candidate)
                self.assertEqual(json.loads(policy.read_text())["port"], candidate)

                code, response = tool(output, "trial", {"revision": status()["revision"],
                                                         "port": candidate, "enabled": False})
                self.assertEqual(code, 0, response)
                self.assertTrue(status()["ssh"]["active"])
                token = response["trial"]["token"]
                self.assertEqual(tool(output, "confirm", {"token": token})[0], 0)
                self.assertTrue(eventually(lambda: not status()["ssh"]["active"]))
                self.assertFalse(status()["ssh"]["enabled"])
                self.assertFalse(status()["sftp"]["enabled"])
                self.assertFalse(status()["sftp"]["active"])
                self.assertEqual(status()["sftp"]["active_port"], 0)
                self.assertEqual(status()["ssh"]["recovery_port"], 2222)
                self.assertEqual(tool(output, "telnet-password", {"revision": status()["revision"],
                                                                  "password": "fixture password"})[0], 4)
            finally:
                daemon.terminate()
                daemon.wait(timeout=5)

    def test_ssh_trial_after_state_becomes_ready_without_policy(self):
        if port_open(2222):
            self.skipTest("the loopback recovery port is already in use")
        with tempfile.TemporaryDirectory(prefix="rvlate-") as directory:
            root = pathlib.Path(directory)
            run = root / "run"
            state = root / "state"
            run.mkdir()
            state.mkdir()
            ready = root / "ready"
            require = root / "require"
            require.write_text(f'#!/bin/sh\ntest "$1" = require && test -f "{ready}"\n')
            require.chmod(0o700)
            output = root / "remote"
            compile_fixture("remote-access", output, RUN=run, STATE=state, REQUIRE=require,
                            DROPBEAR=fixture_dropbear(root))
            daemon = subprocess.Popen([output, "supervise", "127.0.0.1"])
            try:
                self.assertTrue(eventually(lambda: tool(output, "status")[1]["ssh"]["active"]))
                candidate = free_port()
                request = {"revision": "0" * 64, "enabled": True, "port": candidate}
                code, response = tool(output, "trial", request)
                self.assertEqual((code, response["error"]), (4, "state"))
                self.assertFalse(port_open(candidate))
                ready.touch()
                code, response = tool(output, "trial", request)
                self.assertEqual(code, 0, response)
                self.assertTrue(port_open(candidate))
                self.assertTrue(port_open(2222))
                self.assertFalse((state / "remote-ssh.json").exists())
                self.assertEqual(tool(output, "cancel", {"token": response["trial"]["token"]})[0], 0)
                self.assertTrue(eventually(lambda: not port_open(candidate)))
                self.assertTrue(port_open(2222))
            finally:
                daemon.terminate()
                daemon.wait(timeout=5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
