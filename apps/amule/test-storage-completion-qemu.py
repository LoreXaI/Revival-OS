#!/usr/bin/env python3
"""Transfer files through real aMule on the validated RAID1 storage mounts."""

import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import re
import runpy
import shlex
import socket
import subprocess
import tempfile
import time

import pexpect


HERE = Path(__file__).resolve().parent
RUNTIME_TEST = runpy.run_path(str(HERE / "test-runtime-qemu.py"))
BENCH = runpy.run_path(str(HERE / "bench-local-qemu.py"))
SHELL = RUNTIME_TEST["SHELL"]
WAIT = BENCH["wait_for"]
DATA = RUNTIME_TEST["DATA"]
STATE = RUNTIME_TEST["STATE"] + "/apps/data/amule/core"
SERVICE = RUNTIME_TEST["SERVICE"]
CMD = "/run/revival-apps/amule/payload/bin/amulecmd -f /run/amule-test-ec"
MIB = 1024**2
LOW_SPACE_RESERVE = str(Path(DATA).parent / ".fixture-low-space")


def spawn_client(args, work, port, stack):
    root = RUNTIME_TEST["stage"](args, work)
    disk = work / "system.raw"
    RUNTIME_TEST["RELEASE"]["make_disk"](root, args.state, disk)
    command = [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
        "-audio", "none", "-netdev", f"socket,id=lab,connect=127.0.0.1:{port}",
        "-device", "rtl8139,netdev=lab,romfile=,mac=52:54:00:77:00:02",
        "-kernel", str(args.kernel), "-dtb", str(args.dtb),
        "-drive", f"file={disk},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
    ]
    for role in ("a", "b"):
        member = work / f"raid-{role}.raw"
        with member.open("xb") as file:
            file.truncate(512 * MIB)
        command.extend(["-drive", f"file={member},if=scsi,format=raw"])
    guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=60)
    guest.logfile_read = stack.enter_context((args.output / "client.console.log").open("w"))
    stack.callback(guest.close, force=True)
    guest.expect(r"# $")
    RUNTIME_TEST["prepare_guest"](guest, BENCH["CLIENT"], ed2k=True)
    RUNTIME_TEST["prepare_raid"](guest)
    SHELL(guest, "umask 077; install -d -m 0700 -o 454 -g 454 " + STATE + " && "
          f"printf '{BENCH['PEER']}:4661,1,Revival isolated lab\\n' >{STATE}/staticservers.dat && "
          f"printf '[eMule]\\nFilterLanIPs=0\\nNewVersionCheck=0\\n' >{STATE}/amule.conf && "
          f"chown 454:454 {STATE}/staticservers.dat {STATE}/amule.conf && ! ip route | grep -q '^default '")
    return guest


def start_client(guest):
    SHELL(guest, f"{SERVICE} start && umask 077 && "
          f"{CMD} --create-config-from {STATE}/amule.conf")
    WAIT(guest, "grep -q ' with HighID' /run/revival-amule/jail/logs/amuled.log")


def counters(guest):
    output = SHELL(guest, "set -- $(cat /sys/block/md0/stat); printf 'MD_SECTORS %s %s\\n' \"$3\" \"$7\"")
    sectors = re.search(r"^MD_SECTORS (\d+) (\d+)\s*$", output, re.M)
    return tuple(map(int, sectors.groups()))


def restart_peer(peer):
    SHELL(peer, "kill -TERM $(cat /mnt/core.pid)")
    WAIT(peer, "! kill -0 $(cat /mnt/core.pid) 2>/dev/null")
    BENCH["start_core"](peer)
    WAIT(peer, "grep -q ' with HighID' /mnt/core.log")


def apply_low_space(guest, target, partial_inode):
    available = f"df -kP {DATA} | awk 'NR==2 {{print $4}}'"
    SHELL(guest, "pidof amuled >/run/amule-low-space.pid && "
          f"free_kib=$({available}) && test \"$free_kib\" -ge 131072 && "
          f"fallocate -l \"$(((free_kib - 96 * 1024) * 1024))\" {LOW_SPACE_RESERVE} && "
          f"test \"$({available})\" -lt 131072")
    WAIT(guest, f"{CMD} -c 'show dl' | grep -Fq 'Insufficient disk space'", seconds=20)
    SHELL(guest, "test \"$(pidof amuled)\" = \"$(cat /run/amule-low-space.pid)\" && "
          f"test \"$(stat -c %i {DATA}/temp/*.part)\" = {partial_inode} && "
          f"test -s {DATA}/temp/*.part.met && test ! -e {target}")


def complete(guest, fixture, shared, *, peer_for_resume=None, low_space=False):
    if not low_space:
        SHELL(guest, "sync")
        first = counters(guest)
    target = DATA + "/incoming/" + fixture["name"]
    link = (f"ed2k://|file|{fixture['name']}|{fixture['bytes']}|{fixture['ed2k']}|/"
            f"|sources,{BENCH['PEER']}:4662|/")
    add = f"{CMD} -c " + shlex.quote("add " + link)
    SHELL(guest, add)
    partial_inode = None
    resumed = False
    deadline = time.monotonic() + 160
    while time.monotonic() < deadline:
        output = SHELL(guest, f"for part in {DATA}/temp/*.part; do test ! -f \"$part\" || "
                       f"printf 'PART_INODE %s\\n' \"$(stat -c %i \"$part\")\"; done; "
                       f"test ! -f {target} || printf 'FINAL_INODE %s\\n' \"$(stat -c %i {target})\"")
        observed = re.search(r"^PART_INODE (\d+)\s*$", output, re.M)
        if observed:
            assert partial_inode is None or partial_inode == int(observed[1]), output
            partial_inode = int(observed[1])
            if peer_for_resume is not None and not resumed:
                status = SHELL(guest, f"{CMD} -c 'show dl'")
                percent = re.search(r"\[(\d+\.\d+)%\]", status)
                if percent and 5 <= float(percent[1]) <= 75:
                    if low_space:
                        apply_low_space(guest, target, partial_inode)
                    SHELL(guest, f"{SERVICE} stop && "
                          f"test \"$(stat -c %i {DATA}/temp/*.part)\" = {partial_inode} && "
                          f"test -s {DATA}/temp/*.part.met")
                    if low_space:
                        SHELL(guest, f"rm {LOW_SPACE_RESERVE}")
                    restart_peer(peer_for_resume)
                    start_client(guest)
                    status = SHELL(guest, f"{CMD} -c 'show dl'")
                    restored = re.search(r"\[(\d+\.\d+)%\]", status)
                    assert fixture["name"] in status and restored and float(restored[1]) >= 5, status
                    if low_space:
                        # The low-space pause is persisted across shutdown.
                        SHELL(guest, f"{CMD} -c " + shlex.quote("resume " + fixture["name"]))
                    SHELL(guest, add)
                    resumed = True
        final = re.search(r"^FINAL_INODE (\d+)\s*$", output, re.M)
        if final and not observed:
            break
        time.sleep(0.5)
    else:
        raise RuntimeError(f"download did not complete: {fixture['name']}")
    if not low_space:
        SHELL(guest, "sync")
        last = counters(guest)
    WAIT(guest, f"/fixture/occupy-api completed-receipt {target}")
    output = SHELL(guest, f"sha256sum {target}")
    assert peer_for_resume is None or resumed, "did not observe a partially downloaded file at restart"
    assert partial_inode and (partial_inode == int(final[1])) == shared, (partial_inode, final[1])
    assert re.search(rf"^{fixture['sha256']}\s+", output, re.M), output
    result = {"layout": "shared" if shared else "fallback", "payload_mib": fixture["bytes"] / MIB,
              "part_inode": partial_inode, "incoming_inode": int(final[1]),
              "sha256_verified": True, "resumed": resumed}
    if low_space:
        result["low_space_pause_verified"] = True
    else:
        result.update(read_mib=(last[0] - first[0]) / 2048, written_mib=(last[1] - first[1]) / 2048)
    print(json.dumps(result), flush=True)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "root", "state", "kernel", "dtb", "payload", "cc", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="revival-amule-completion-") as directory, ExitStack() as stack:
        work = Path(directory)
        files = work / "peer"
        files.mkdir()
        BENCH["config"](files, BENCH["PEER"], 8192, 8192)
        subprocess.run(["cp", "-a", args.payload, files / "app"], check=True)
        subprocess.run([args.cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                        HERE / "bench-ed2k-server.c", "-o", files / "lab-server"], check=True)
        fixtures = [BENCH["make_file"](files, label, 24 * MIB)
                    for label in ("shared", "fallback", "low-space")]
        disk = work / "peer.ext4"
        with disk.open("xb") as file:
            file.truncate(256 * MIB)
        subprocess.run(["mkfs.ext4", "-q", "-d", files, disk], check=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        peer = BENCH["spawn"](args, work, "peer", f"socket,id=lab,listen=127.0.0.1:{port}", stack)
        peer.expect(r"# $")
        guest = spawn_client(args, work, port, stack)
        peer.sendline("")
        BENCH["ready"](peer, BENCH["PEER"])
        SHELL(peer, "/mnt/lab-server >/mnt/server.log 2>&1 & echo $! >/mnt/server.pid")
        BENCH["start_core"](peer)
        WAIT(peer, "grep -q ' with HighID' /mnt/core.log")
        start_client(guest)
        shared = complete(guest, fixtures[0], True, peer_for_resume=peer)
        SHELL(guest, f"{SERVICE} stop && mkdir {DATA}/unpublished")
        restart_peer(peer)
        start_client(guest)
        fallback = complete(guest, fixtures[1], False)
        assert fallback["written_mib"] - shared["written_mib"] >= 20, (shared, fallback)
        SHELL(guest, f"{SERVICE} stop && rmdir {DATA}/unpublished")
        restart_peer(peer)
        start_client(guest)
        complete(guest, fixtures[2], True, peer_for_resume=peer, low_space=True)
        SHELL(guest, f"{SERVICE} stop && sync")
    print("PASS real ARM926 aMule completion on RAID1, shared mount avoids the second data write")
    print("PASS real ARM926 aMule pauses on minimum free space and resumes the intact partial file")


if __name__ == "__main__":
    main()
