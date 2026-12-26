#!/usr/bin/env python3
"""Check SMB discovery on synthetic procfs and service files, including optional ARM926."""
import argparse
from pathlib import Path
import shlex
import subprocess
from tempfile import TemporaryDirectory


HERE = Path(__file__).resolve().parent
ADDRESS = "0F02000A"
ROW = f"1: {ADDRESS}:01BD 00000000:0000 0A 00000000:00000000 00:00000000 00000000 0 0 12345 1 0 0 0\n"
EXECUTABLES = {
    "stock": "usr/sbin/smbd",
    "cesa": "usr/libexec/revival/samba-cesa/smbd",
    "s1": "usr/libexec/revival/samba-s1/smbd",
    "foreign": "other",
}


def fixture(root, case):
    for name in EXECUTABLES.values():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    pid = root / "run/revival-smb/managed.pid"
    pid.parent.mkdir(parents=True)
    records = {"pid_extra": "245 999\n", "pid_multi": "245\n999\n", "pid_nolf": "245",
               "pid_one": "1\n", "pid_missing_process": "246\n"}
    if case != "no_pid":
        pid.write_text(records.get(case, "245\n"))
    if case == "pid_link":
        pid.rename(pid.parent / "real")
        pid.symlink_to("real")
    proc = root / "proc/245"
    fds = proc / "fd"
    fds.mkdir(parents=True)
    if case != "missing_exe":
        (proc / "exe").symlink_to(root / EXECUTABLES.get(case, EXECUTABLES["s1"]))
    other = ROW.replace("12345", "12346")
    rows = {
        "address": ROW.replace(ADDRESS, "0F02000B"),
        "port": ROW.replace("01BD", "05A5"),
        "wildcard": ROW.replace(ADDRESS, "00000000"),
        "established": ROW.replace(" 0A ", " 01 "),
        "foreign_listener": other,
        "both": other + ROW,
        "tcp_partial": ROW.rstrip(),
        "inode_malformed": ROW.replace("12345", "foo"),
        "large_inode": ROW.replace("12345", "12400000001"),
    }
    tcp = root / "proc/net/tcp"
    tcp.parent.mkdir()
    if case != "tcp_missing":
        tcp.write_text("sl local_address rem_address st\n" + rows.get(case, ROW))
    inode = "12400000001" if case == "large_inode" else "12345"
    for fd in range(21):
        if (case, fd) in (("missing_socket", 9), ("missing_other_fd", 6)):
            continue
        target = "pipe:[12345]"
        if fd == (0 if case == "early_match" else 9):
            target = f"socket:[{inode}]" + ("bad" if case == "prefix" else "")
        (fds / str(fd)).symlink_to(target)


def check_listener(command):
    positive = ("stock", "cesa", "s1", "both", "early_match", "missing_other_fd", "large_inode")
    negative = ("no_pid", "pid_link", "pid_extra", "pid_nolf", "pid_one", "pid_missing_process",
                "foreign", "missing_exe", "address", "port", "wildcard", "established",
                "foreign_listener", "missing_socket", "prefix", "tcp_missing", "inode_malformed",
                "pid_multi", "tcp_partial")
    for case in positive + negative:
        with TemporaryDirectory() as name:
            fixture(Path(name), case)
            result = subprocess.run([*command, ADDRESS], cwd=name, timeout=5, capture_output=True)
            assert result.returncode == int(case in negative), (case, result)
    print(f"PASS {len(positive)} owned listeners and {len(negative)} rejected inputs")


def check_dispatch(command):
    # Use the shipped publish/withdraw and refresh branches. Replace all
    # daemon interactions and run in a private working directory.
    source = (HERE / "revival-discovery").read_text()
    functions = source[source.index("publish_service()"):source.index('if [ "$action" = stop ]')]
    dispatch = source[source.index("changed=0\n"):]
    dispatch = dispatch.replace("start-stop-daemon ", "fake_daemon ").replace(
        "kill -HUP ", "fake_signal -HUP ").replace("chown avahi:avahi ", ": ")
    assert not any(word in functions + dispatch for word in ("kill ", "start-stop-daemon ", "chown ", " /proc", " /run"))
    wrapper = source[source.index("smb_listening()"):source.index("https_port()")]
    wrapper = wrapper.replace("/usr/libexec/revival/discovery-smb-listening", shlex.join(command))
    stub = """
set -eu
runtime=./run
smb_service=./run/services/smb.service
https_service=./run/services/https.service
wsdd=wsdd2 avahi=avahi config=config interface=eth0 host=lab address_hex=$1
process_pid() { test -f "$runtime/$1.live" || return 1; echo 42; }
fake_daemon() { echo start; touch "$runtime/wsdd2.live"; }
fake_signal() { echo reload; }
stop() { if test -f "$runtime/$1.live"; then echo stop; rm "$runtime/$1.live"; fi; }
https_port() { test -f "$runtime/web.live" || return 1; echo 1445; }
"""
    port = ROW.replace("01BD", "05A5")
    states = (
        ("publish", ROW, True, True, "start reload"),
        ("steady", ROW, True, True, ""),
        ("missing_owner", ROW.replace("12345", "12346"), True, False, "stop reload"),
        ("recover", ROW, True, True, "start reload"),
        ("web_down", ROW, False, True, "reload"),
        ("port_changed", port, False, False, "stop reload"),
        ("web_only", port, True, False, "reload"),
        ("both_again", ROW, True, True, "start reload"),
        ("restart_wsdd", ROW, True, True, "start"),
    )
    with TemporaryDirectory() as name:
        root = Path(name)
        fixture(root, "s1")
        runtime = root / "run"
        services = runtime / "services"
        services.mkdir()
        (runtime / "avahi.live").touch()
        (root / "dispatch.sh").write_text(stub + wrapper + functions + dispatch)
        for case, row, web, smb, action in states:
            (root / "proc/net/tcp").write_text(row)
            if web:
                (runtime / "web.live").touch()
            else:
                (runtime / "web.live").unlink(missing_ok=True)
            if case == "restart_wsdd":
                (runtime / "wsdd2.live").unlink()
            result = subprocess.run(["busybox", "sh", "dispatch.sh", ADDRESS], cwd=root,
                                    text=True, capture_output=True, timeout=5, check=True)
            assert " ".join(result.stdout.split()) == action, (case, result)
            assert (services / "smb.service").exists() == (runtime / "wsdd2.live").exists() == smb
            assert (services / "https.service").exists() == web
    print(f"PASS {len(states)} discovery transitions")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm-cc")
    parser.add_argument("--qemu", default="qemu-arm")
    args = parser.parse_args()
    command = []
    if args.arm_cc:
        sysroot = subprocess.check_output([args.arm_cc, "-print-sysroot"], text=True).strip()
        command = [args.qemu, "-cpu", "arm926", "-L", sysroot]
    with TemporaryDirectory() as directory:
        binary = Path(directory) / "listener"
        subprocess.run([args.arm_cc or "cc", "-std=c11", "-Os", "-Wall", "-Wextra", "-Werror",
                        "-s", '-DTEST_ROOT="."', HERE / "discovery-smb-listening.c", "-o", binary], check=True)
        command.append(str(binary))
        check_listener(command)
        check_dispatch(command)


if __name__ == "__main__":
    main()
