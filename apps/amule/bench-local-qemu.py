#!/usr/bin/env python3
"""Compare aMule on an isolated ARM926 client with a second ARM926 peer."""

import argparse
from contextlib import ExitStack
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shlex
import shutil
import socket
import statistics
import subprocess
import tempfile
import time

import pexpect


HERE = Path(__file__).resolve().parent
SHELL = runpy.run_path(str(HERE.parents[1] / "buildroot/phase5/test-services-qemu.py"))["shell"]
TORRENT = runpy.run_path(str(HERE.parents[1] / "buildroot/full-system/test-rtorrent-hash.py"))
MIB = 1024**2
CLIENT = "10.77.0.2"
PEER = "10.77.0.3"

SNAPSHOT = """#!/bin/sh
set -eu
printf 'AMULE_SAMPLE %s ' "$(cut -d' ' -f1 /proc/uptime)"
awk 'NR==1 {sum=0; for(i=2;i<=9;i++) sum+=$i; printf "%d %d ",sum,$5+$6}' /proc/stat
awk '$1=="MemAvailable:" {printf "%s ",$2}' /proc/meminfo
for process in core api; do
    pid=$(cat "/mnt/$process.pid")
    sed 's/^.*) //' "/proc/$pid/stat" | awk '{printf "%s %s ",$12,$13}'
    awk '$1=="VmRSS:" || $1=="RssAnon:" {printf "%s ",$2}' "/proc/$pid/status"
done
awk '$1=="eth0:" {printf "%s %s\\n",$2,$10}' /proc/net/dev
"""
RECHECK = """#!/bin/sh
set -eu
export LC_ALL=C HOME=/mnt
unset REVIVAL_LIBTORRENT_CESA LD_PRELOAD
read_sample() {
    read -r uptime ignored </proc/uptime
    rx=$(awk '$1=="eth0:" {print $2}' /proc/net/dev)
}
read_sample
start=$uptime start_rx=$rx
/usr/bin/rtorrent -n -O import=fixture.rc >console.log 2>&1 &
child=$!
trap 'kill -TERM "$child" 2>/dev/null || :' EXIT
for attempt in $(seq 1 300); do
    kill -0 "$child" 2>/dev/null || exit 1
    if grep -q 'Hash done' hash.log 2>/dev/null; then
        read_sample
        cpu=$(sed 's/^.*) //' "/proc/$child/stat" | awk '{print $12 + $13}')
        pieces=$(grep -c 'Done chunk' hash.log)
        printf 'RECHECK %s %s %s %s %s\\n' "$start" "$uptime" "$cpu" "$pieces" "$((rx - start_rx))" >result.new
        kill -INT "$child"
        wait "$child"
        trap - EXIT
        mv result.new result
        exit 0
    fi
    sleep 0.1
done
exit 1
"""
SAMPLE_FIELDS = (
    "uptime_s", "total_ticks", "idle_ticks", "available_kib",
    "core_user", "core_system", "core_rss_kib", "core_anon_kib",
    "api_user", "api_system", "api_rss_kib", "api_anon_kib", "rx_bytes", "tx_bytes",
)


def md4(data):
    return subprocess.check_output(
        ["openssl", "dgst", "-provider", "legacy", "-md4", "-binary"], input=data,
    )


def make_file(root, label, size):
    data = hashlib.shake_256(f"Revival aMule benchmark {label}".encode()).digest(size)
    filename = f"{label}.bin"
    (root / "incoming" / filename).write_bytes(data)
    size_of_part = 9_728_000
    parts = [md4(data[offset:offset + size_of_part]) for offset in range(0, len(data), size_of_part)]
    ed2k = parts[0] if len(parts) == 1 else md4(b"".join(parts))
    return {"name": filename, "bytes": size, "sha256": hashlib.sha256(data).hexdigest(), "ed2k": ed2k.hex()}


def config(root, address, download_kib, upload_kib):
    settings = root / "config"
    settings.mkdir()
    (root / "temp").mkdir()
    (root / "incoming").mkdir()
    (settings / "staticservers.dat").write_text(f"{PEER}:4661,1,Revival isolated lab\n")
    (settings / "amule.conf").write_text(
        "[eMule]\nAutoconnect=1\nReconnect=0\nConnectToED2K=1\nConnectToKad=0\n"
        "FilterLanIPs=0\nServerlist=0\nIPFilterAutoLoad=0\nNewVersionCheck=0\nGeoIPAutoUpdate=0\n"
        "UPnPEnabled=0\nAddServerListFromServer=0\nAddServerListFromClient=0\n"
        f"Address={address}\nPort=4662\nUDPPort=4672\n"
        f"TempDir=/mnt/temp\nIncomingDir=/mnt/incoming\nMaxDownload={download_kib}\nMaxUpload={upload_kib}\n"
        "CheckDiskspace=1\nMinFreeDiskSpace=1024\n"
        "MaxConnections=100\nMaxConnectionsPerFiveSeconds=15\nMaxSourcesPerFile=100\nQueueSizePref=50\n"
        "[ExternalConnect]\nAcceptExternalConnections=1\nECAddress=127.0.0.1\nECPort=14712\n"
        "ECPassword=9dd4e461268c8034f5c8564e155c67a6\nRequireEncryption=1\n"
        "[Obfuscation]\nIsClientCryptLayerSupported=1\nIsCryptLayerRequested=1\nIsCryptLayerRequired=0\n"
    )
    (settings / "amuleapi.conf").write_text(
        "[Server]\nBindAddress=127.0.0.1\nPort=14713\nBasePath=/amule\n"
        "[EC]\nHost=127.0.0.1\nPort=14712\n"
        "PasswordMD5=9dd4e461268c8034f5c8564e155c67a6\nEncryption=1\n"
    )


def stage(args, work):
    fixtures = {role: work / role for role in ("peer", "client")}
    for role, address, down, up in (("peer", PEER, 8192, 8192), ("client", CLIENT, 2048, 128)):
        fixtures[role].mkdir()
        config(fixtures[role], address, down, up)
        shutil.copytree(args.payload, fixtures[role] / "app")
    subprocess.run([args.cc, "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror", HERE / "bench-ed2k-server.c",
                    "-o", fixtures["peer"] / "lab-server"], check=True)
    incoming = fixtures["client"]
    (incoming / "sample").write_text(SNAPSHOT)
    (incoming / "verify-rtorrent").write_text(RECHECK)
    data = hashlib.shake_256(b"Revival concurrent rTorrent piece verification").digest(args.recheck_mib * MIB)
    (incoming / "recheck.bin").write_bytes(data)
    info = {b"length": len(data), b"name": b"recheck.bin", b"piece length": 256 * 1024,
            b"pieces": b"".join(TORRENT["piece_digests"](data)), b"private": 1}
    (incoming / "fixture.torrent").write_bytes(TORRENT["BENCODE"]({b"info": info, b"announce": b"http://127.0.0.1:1"}))
    (incoming / "fixture.rc").write_text(TORRENT["CONFIG"].replace("directory.default.set = .", "directory.default.set = /mnt"))
    del data
    tests = {"normal": [], "concurrent": [], "upload": [], "raised": []}
    for variant, files in tests.items():
        if variant == "raised" and not args.raised:
            continue
        publishing = fixtures["client" if variant == "upload" else "peer"]
        size = (args.upload_mib if variant == "upload" else args.download_mib) * MIB
        for index in range(args.repeat):
            files.append(make_file(publishing, f"{variant}-{index+1}", size))
    for role, directory in fixtures.items():
        disk = work / f"{role}.ext4"
        size = sum(path.stat().st_size for path in directory.rglob("*") if path.is_file())
        # Leave space for the files received from the other peer and native state.
        capacity = size + (args.download_mib * args.repeat * 3 + args.upload_mib * args.repeat + 1280) * MIB
        with disk.open("xb") as file:
            file.truncate(capacity)
        subprocess.run(["mkfs.ext4", "-q", "-d", directory, disk], check=True)
    return tests


def spawn(args, work, role, network, stack):
    console = stack.enter_context((args.output / f"{role}.console.log").open("w"))
    mac_suffix = "02" if role == "client" else "03"
    guest = pexpect.spawn(str(args.qemu), [
        "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot", "-audio", "none",
        "-netdev", network, "-device", f"rtl8139,netdev=lab,romfile=,mac=52:54:00:77:00:{mac_suffix}",
        "-kernel", str(args.kernel), "-dtb", str(args.dtb),
        "-drive", f"file={args.root},if=scsi,format=raw,readonly=on",
        "-drive", f"file={work / (role + '.ext4')},if=scsi,format=raw",
        "-append", "console=ttyAMA0,115200 root=/dev/sda rootwait ro rootflags=noload init=/bin/sh panic=-1",
    ], encoding="utf-8", codec_errors="replace", timeout=60)
    stack.callback(guest.close, force=True)
    guest.logfile_read = console
    return guest


def ready(guest, address):
    guest.expect(r"# $")
    SHELL(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
          "mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs /run && mount /dev/sdb /mnt && "
          "ip link set lo up && ip link set eth0 up && " + f"ip addr add {address}/24 dev eth0 && "
          "! ip route | grep -q '^default '")


def start_core(guest):
    SHELL(guest, "(export LC_ALL=C HOME=/mnt; exec /mnt/app/bin/amuled -c /mnt/config --log-stdout) "
          ">/mnt/core.log 2>&1 & echo $! >/mnt/core.pid")


def wait_for(guest, expression, seconds=30):
    SHELL(guest, f"for attempt in $(seq {seconds}); do if {expression}; then break; fi; sleep 1; done; {expression}")


def connect_pair(client, peer, *, restart=False):
    if restart:
        SHELL(client, 'if kill -0 $(cat /mnt/api.pid) 2>/dev/null; then kill -TERM $(cat /mnt/api.pid); fi')
        for guest in (client, peer):
            SHELL(guest, "kill -TERM $(cat /mnt/core.pid)")
        for guest in (client, peer):
            wait_for(guest, "! kill -0 $(cat /mnt/core.pid) 2>/dev/null")
        wait_for(client, "! kill -0 $(cat /mnt/api.pid) 2>/dev/null")
    start_core(peer)
    start_core(client)
    for guest in (peer, client):
        wait_for(guest, "grep -q ' with HighID' /mnt/core.log")
    SHELL(client, "(export LC_ALL=C HOME=/mnt; exec /mnt/app/bin/amuleapi --config-dir=/mnt/config) "
          ">/mnt/api.log 2>&1 & echo $! >/mnt/api.pid")
    wait_for(client, "grep -qi 'listening on' /mnt/api.log")


def snapshot(guest):
    output = SHELL(guest, "sh /mnt/sample")
    line = re.search(r"^AMULE_SAMPLE ((?:[0-9.]+ )+[0-9]+)\s*$", output, re.M)
    if not line:
        raise RuntimeError(f"missing process sample: {output[-400:]}")
    values = line[1].split()
    return dict(zip(SAMPLE_FIELDS, (float(values[0]), *map(int, values[1:])), strict=True))


def counters(first, last):
    elapsed = last["uptime_s"] - first["uptime_s"]
    total = last["total_ticks"] - first["total_ticks"]
    idle = last["idle_ticks"] - first["idle_ticks"]
    if elapsed <= 0 or total <= 0:
        raise ValueError("non-increasing guest counters")
    cpu = {field + "_pct": 100 * (last[field] - first[field]) / total
           for field in ("core_user", "core_system", "api_user", "api_system")}
    return {"elapsed_s": round(elapsed, 2), "guest_cpu_pct": round(100 * (total - idle) / total, 2),
            "amule_cpu_pct": round(sum(cpu.values()), 2), **cpu,
            "rss_start_kib": first["core_rss_kib"] + first["api_rss_kib"],
            "rss_end_kib": last["core_rss_kib"] + last["api_rss_kib"],
            "anon_start_kib": first["core_anon_kib"] + first["api_anon_kib"],
            "anon_end_kib": last["core_anon_kib"] + last["api_anon_kib"],
            "ram_available_end_kib": last["available_kib"]}


def add_link(receiver, source, fixture):
    link = (f"ed2k://|file|{fixture['name']}|{fixture['bytes']}|{fixture['ed2k']}|/"
            f"|sources,{source}:4662|/")
    text_command = "LC_ALL=C HOME=/mnt /mnt/app/bin/amulecmd -p 14712 -P x -c "
    SHELL(receiver, text_command + shlex.quote("add " + link))
    safe_name = shlex.quote(fixture["name"])
    SHELL(receiver, text_command + "'show dl' | grep -F " + safe_name +
          " || test -f /mnt/incoming/" + safe_name)


def set_download_limit(client, kib_per_s):
    text_command = "LC_ALL=C HOME=/mnt /mnt/app/bin/amulecmd -p 14712 -P x -c "
    SHELL(client, text_command + shlex.quote(f"set bwlimit down {kib_per_s}"))
    SHELL(client, text_command + "'get bwlimits' | grep -F " + str(kib_per_s))


def verified(receiver, fixture):
    output = SHELL(receiver, f"sha256sum /mnt/incoming/{fixture['name']}")
    if not re.search(rf"^{fixture['sha256']}\s+", output, re.M):
        raise RuntimeError(f"file integrity check failed for {fixture['name']}")


def start_recheck(client, label):
    directory = f"/mnt/rt-{label}"
    SHELL(client, f"mkdir {directory} {directory}/session && "
          f"cp /mnt/fixture.rc /mnt/fixture.torrent {directory}/ && "
          f"(cd {directory} && sh /mnt/verify-rtorrent) >{directory}/worker.log 2>&1 & "
          "echo $! >/mnt/recheck.pid")


def check_recheck(client, label, size_mib):
    directory = f"/mnt/rt-{label}"
    wait_for(client, f"test -f {directory}/result || ! kill -0 $(cat /mnt/recheck.pid) 2>/dev/null")
    output = SHELL(client, f"if test -f {directory}/result; then cat {directory}/result; "
                   f"else tail -n 15 {directory}/worker.log {directory}/console.log; fi")
    match = re.search(r"^RECHECK ([0-9.]+) ([0-9.]+) (\d+) (\d+) (\d+)\s*$", output, re.M)
    if not match:
        raise RuntimeError(f"rTorrent recheck failed: {output[-1800:]}")
    start, end = map(float, match.groups()[:2])
    ticks, pieces, received = map(int, match.groups()[2:])
    if pieces != size_mib * 4 or end <= start:
        raise RuntimeError(f"rTorrent accepted {pieces} pieces out of {size_mib*4}")
    return {"start_s": start, "end_s": end, "elapsed_s": round(end - start, 2), "cpu_ticks": ticks,
            "pieces": pieces, "amule_nic_rx_during_recheck": received,
            "mib_per_s": round(size_mib / (end - start), 3)}


def transfer(client, peer, variant, fixture, recheck_mib):
    upload = variant == "upload"
    receiver, address = (peer, CLIENT) if upload else (client, PEER)
    if variant == "concurrent":
        SHELL(client, "cat /mnt/recheck.bin >/dev/null")
    first = snapshot(client)
    add_link(receiver, address, fixture)
    deadline = time.monotonic() + 120
    recheck = None
    samples = [first]
    while time.monotonic() < deadline:
        samples.append(snapshot(client))
        output = SHELL(receiver, f"if test -f /mnt/incoming/{fixture['name']}; then echo AMULE_FILE_READY; fi")
        if re.search(r"^AMULE_FILE_READY\s*$", output, re.M):
            break
        if variant == "concurrent" and recheck is None and samples[-1]["rx_bytes"] - first["rx_bytes"] > MIB:
            recheck = fixture["name"].removesuffix(".bin")
            start_recheck(client, recheck)
        time.sleep(1)
    else:
        for guest in (client, peer):
            SHELL(guest, "tail -n 40 /mnt/core.log; ls -l /mnt/temp /mnt/incoming")
        raise TimeoutError(f"transfer incomplete: {fixture['name']}")
    last = snapshot(client)
    result = counters(first, last)
    if variant == "concurrent":
        if not recheck:
            raise RuntimeError("recheck failed to overlap the transfer")
        verification = check_recheck(client, recheck, recheck_mib)
        overlap = min(last["uptime_s"], verification["end_s"]) - verification["start_s"]
        if overlap <= 0 or verification["amule_nic_rx_during_recheck"] <= 0:
            raise RuntimeError(f"no overlapping transfer activity: {verification}")
        result.update(recheck=verification, overlap_s=round(overlap, 2))
    verified(receiver, fixture)
    size = fixture["bytes"] / MIB
    result["mib_per_s"] = round(size / result["elapsed_s"], 3)
    result["amule_cpu_ms_per_mib"] = round(10 * result["elapsed_s"] * result["amule_cpu_pct"] / size, 1)
    result["rss_peak_kib"] = max(row["core_rss_kib"] + row["api_rss_kib"] for row in samples + [last])
    return {"test": variant, **fixture, **result, "samples": samples}


def idle_window(client, test, duration):
    first = snapshot(client)
    samples = [first]
    for spent in range(0, duration, 5):
        time.sleep(min(duration - spent, 5))
        samples.append(snapshot(client))
    return {"test": test, **counters(first, samples[-1]), "samples": samples}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("qemu", "kernel", "dtb", "root", "payload", "output"):
        parser.add_argument("--" + path, type=lambda s: Path(s).resolve(), required=True)
    parser.add_argument("--cc", type=lambda s: Path(s).absolute(), required=True)
    parser.add_argument("--repeat", type=int, default=3, choices=range(1, 6))
    parser.add_argument("--download-mib", type=int, default=40, choices=range(8, 81))
    parser.add_argument("--upload-mib", type=int, default=3, choices=range(1, 9))
    parser.add_argument("--recheck-mib", type=int, default=128, choices=range(32, 257))
    parser.add_argument("--idle-seconds", type=int, default=60)
    parser.add_argument("--settle-seconds", type=int, default=30)
    parser.add_argument("--raised", action="store_true", help="repeat downloads at 8192 KiB/s")
    args = parser.parse_args()
    os.umask(0o077)
    args.output.mkdir()
    with tempfile.TemporaryDirectory(prefix="revival-amule-bench-") as temp, ExitStack() as stack:
        work = Path(temp)
        tests = stage(args, work)
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        sock.close()
        peer = spawn(args, work, "peer", f"socket,id=lab,listen=127.0.0.1:{port}", stack)
        peer.expect(r"# $")
        peer.sendline("")
        client = spawn(args, work, "client", f"socket,id=lab,connect=127.0.0.1:{port}", stack)
        ready(peer, PEER)
        ready(client, CLIENT)
        SHELL(peer, "/mnt/lab-server >/mnt/server.log 2>&1 & echo $! >/mnt/server.pid")
        connect_pair(client, peer)
        with (args.output / "trials.jsonl").open("w", buffering=1) as output:
            def record(result):
                print(json.dumps(result), file=output)
                print(json.dumps({key: value for key, value in result.items() if key != "samples"}), flush=True)

            record(idle_window(client, "connected_idle", args.idle_seconds))
            for index in range(args.repeat):
                SHELL(client, "cat /mnt/recheck.bin >/dev/null")
                isolated = f"isolated-{index+1}"
                start_recheck(client, isolated)
                record({"test": "recheck_isolated", **check_recheck(client, isolated, args.recheck_mib)})
                methods = ("normal", "concurrent") if index % 2 == 0 else ("concurrent", "normal")
                for variant in methods:
                    connect_pair(client, peer, restart=True)
                    record(transfer(client, peer, variant, tests[variant][index], args.recheck_mib))
            for fixture in tests["upload"]:
                connect_pair(client, peer, restart=True)
                record(transfer(client, peer, "upload", fixture, args.recheck_mib))
            record(idle_window(client, "post_transfer_idle", args.settle_seconds))
            if args.raised:
                for fixture in tests["raised"]:
                    connect_pair(client, peer, restart=True)
                    set_download_limit(client, 8192)
                    record(transfer(client, peer, "raised", fixture, args.recheck_mib))

    trials = [json.loads(row) for row in (args.output / "trials.jsonl").read_text().splitlines()]
    for variant in tests:
        values = [trial["mib_per_s"] for trial in trials if trial["test"] == variant]
        if values:
            print(f"{variant}: median {statistics.median(values):.3f} MiB/s, {min(values):.3f}–{max(values):.3f} MiB/s")


if __name__ == "__main__":
    main()
