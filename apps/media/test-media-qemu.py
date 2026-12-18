#!/usr/bin/env python3
"""Verify the signed optional package and direct streaming inside a disposable ARM926 guest."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from html import unescape
import http.client
import json
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile
import time
from urllib.parse import urlsplit

import pexpect


HERE = Path(__file__).resolve().parent
BUILDROOT = HERE.parents[1] / "buildroot"
RELEASE = runpy.run_path(str(BUILDROOT / "full-system/test-release-qemu.py"))
SHELL = runpy.run_path(str(BUILDROOT / "phase5/test-services-qemu.py"))["shell"]
DATA = "/srv/revival/data"
CONTROL = "revivalctl media"
GIB = 1024**3
SIZE = 4 * GIB + 1024


def fixture(work, args):
    source = work / "fixtures"
    source.mkdir()
    shutil.copyfile(args.package, source / "media.swu")
    if args.upgrade:
        shutil.copyfile(args.upgrade, source / "upgrade.swu")
    if args.fixture_trust:
        shutil.copyfile(args.fixture_trust, source / "trust.pem")
    cases = (
        ("avc.mp4", ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]),
        ("hevc.mkv", ["-c:v", "libx265", "-x265-params", "pools=1:frame-threads=1:log-level=error"]),
        ("av1.mkv", ["-c:v", "libaom-av1", "-cpu-used", "8"]),
        ("video.ts", ["-c:v", "mpeg2video"]),
    )
    for name, options in cases:
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=128x72:rate=5",
                        "-t", "1", *options, "-threads", "1", str(source / name)], check=True)
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-c:a", "flac", str(source / "sound.flac")], check=True)
    (source / "avc.srt").write_text("1\n00:00:00,000 --> 00:00:00,500\nRevival fixture\n")
    (source / "marker").write_bytes(b"R")
    for path in source.iterdir():
        path.chmod(0o644)
    image = work / "fixture.ext4"
    with image.open("xb") as file:
        file.truncate(128 * 1024**2)
    subprocess.run(["mkfs.ext4", "-q", "-F", "-d", source, image], check=True)
    if args.fixture_trust:
        for field in ("uid", "gid"):
            subprocess.run(["debugfs", "-w", "-R", f"set_inode_field /trust.pem {field} 0", image],
                           capture_output=True, check=True)
    return image


def request(port, path, method="GET", headers=None, body=None):
    client = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    try:
        client.request(method, path, body=body, headers=headers or {})
        reply = client.getresponse()
        return reply.status, dict(reply.getheaders()), reply.read()
    finally:
        client.close()


def browse(port, object_id):
    service = "urn:schemas-upnp-org:service:ContentDirectory:1"
    form = (f'<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            f's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            f'<u:Browse xmlns:u="{service}"><ObjectID>{object_id}</ObjectID>'
            '<BrowseFlag>BrowseDirectChildren</BrowseFlag><Filter>*</Filter><StartingIndex>0</StartingIndex>'
            '<RequestedCount>0</RequestedCount><SortCriteria></SortCriteria></u:Browse></s:Body></s:Envelope>')
    status, _, text = request(port, "/ctl/ContentDir", "POST",
                              {"SOAPAction": f'"{service}#Browse"', "Content-Type": "text/xml"}, form)
    assert status == 200, (status, text[:400])
    return unescape(text.decode("utf-8"))


def stream_check(port):
    for path in ("/rootDesc.xml", "/"):
        status, _, reply = request(port, path)
        assert status == 200 and reply
    root = browse(port, "0")
    folders = re.findall(r'<container id="([A-Za-z0-9$]+)"', root)
    catalog = root + "".join(browse(port, folder) for folder in folders)
    assert "secret" not in catalog and "incomplete" not in catalog
    for title in ("avc", "hevc", "av1", "video", "sound"):
        assert re.search(fr">{title}(?:\.[a-z0-9]+)?<", catalog, re.IGNORECASE), (title, catalog[:1000])
    candidates = [urlsplit(url).path for url in re.findall(r'http://[^<"]+/MediaItems/[^<"]+', catalog)]
    large = [path for path in candidates if path.endswith(".mp4")]
    assert len(large) >= 2, candidates
    status, headers, payload = request(port, large[0], headers={"Range": f"bytes={SIZE - 16}-{SIZE - 1}"})
    assert status == 206 and headers["Content-Range"] == f"bytes {SIZE - 16}-{SIZE - 1}/{SIZE}"
    assert payload == bytes(15) + b"R", payload
    with ThreadPoolExecutor(max_workers=2) as clients:
        jobs = [clients.submit(request, port, path, "GET", {"Range": "bytes=0-2097151"}) for path in large[:2]]
        for job in jobs:
            status, _, payload = job.result()
            assert status == 206 and len(payload) == 2097152
    print("PASS DLNA catalog, media allowlist, seek beyond 4 GiB and two concurrent HTTP Range clients", flush=True)


def stream_during_raid_check(guest, port, path):
    # Keep one HTTP response open while starting the check, then open a fresh one.
    length = 8 * 1024**2
    with closing(http.client.HTTPConnection("127.0.0.1", port, timeout=15)) as client:
        client.request("GET", path, headers={"Range": f"bytes={SIZE - length}-{SIZE - 1}"})
        reply = client.getresponse()
        assert reply.status == 206 and reply.read(1) == b"\x00"
        SHELL(guest, "cd /sys/class/block/md0/md && grep -Fx max sync_max && echo 2048 >sync_max && "
              "echo check >sync_action && grep -Fx check sync_action && cd / && "
              f"{CONTROL} index | grep -q '\"defer_reason\":\"raid-busy\"'")
        assert reply.read() == bytes(length - 2) + b"R"
    status, _, last = request(port, path, headers={"Range": f"bytes={SIZE - 16}-{SIZE - 1}"})
    assert status == 206 and last == bytes(15) + b"R"
    SHELL(guest, "cd /sys/class/block/md0/md && grep -Fx check sync_action && "
          "echo idle >sync_action && echo max >sync_max && cd /")
    print("PASS established and new DLNA streams during an MD check while indexing is deferred", flush=True)


def verify(guest, port, args):
    SHELL(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && "
          "mount -t tmpfs -o mode=0755,nosuid,nodev tmpfs /run && ip link set lo up && "
          "ip link set eth0 up && ip addr add 10.0.2.15/24 dev eth0 && "
          "(umask 077; printf 'eth0 10.0.2.15 dhcp\\n' >/run/interface) && /usr/sbin/revival-state start")
    SHELL(guest, "test \"$(stat -c '%a:%u:%g' /etc/passwd)\" = 644:0:0 && "
          "test \"$(stat -c '%a:%u:%g' /etc/group)\" = 644:0:0 && "
          "test \"$(stat -c '%a:%u:%g' /etc/shadow)\" = 600:0:0 && "
          "/usr/sbin/revival-accounts --initial-web-admin >/dev/null && "
          "/usr/sbin/revival-accounts --published-admin >/dev/null")
    SHELL(guest, f"{CONTROL} status | grep -q 'not_installed' && ! pidof minidlnad && "
          "mount -o ro,noload /dev/sdd /mnt")
    if args.fixture_trust:
        SHELL(guest, "mount -o bind /mnt/trust.pem /etc/revival/app-signers.pem")
    SHELL(guest, "revivalctl apps inspect /mnt/media.swu && revivalctl apps install /mnt/media.swu")
    SHELL(guest, f"! {CONTROL} start && ! pidof minidlnad && "
          "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
          "--assume-clean --run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
          f"mount /dev/md0 {DATA} && mkdir {DATA}/Films {DATA}/Music {DATA}/Private && "
          f"cp /mnt/*.mkv /mnt/video.ts /mnt/avc.mp4 /mnt/avc.srt {DATA}/Films/ && "
          f"cp /mnt/avc.mp4 {DATA}/Films/another.mp4 && cp /mnt/sound.flac {DATA}/Music/ && "
          f"truncate -s {SIZE} {DATA}/Films/avc.mp4 {DATA}/Films/another.mp4 && "
          f"dd if=/mnt/marker of={DATA}/Films/avc.mp4 bs=1 count=1 seek={SIZE - 1} conv=notrunc && "
          f"dd if=/mnt/marker of={DATA}/Films/another.mp4 bs=1 count=1 seek={SIZE - 1} conv=notrunc && "
          f"cp /mnt/avc.mp4 {DATA}/Private/secret.mp4 && "
          f"ln -s ../Private/secret.mp4 {DATA}/Films/secret.mp4 && "
          f"cp /mnt/avc.mp4 {DATA}/Films/incomplete.mp4.part")
    SHELL(guest, f"revivalctl config set media.library_root {DATA}. && "
          "revivalctl config set media.directory Films,Music && revivalctl config set media.indexing manual")
    SHELL(guest, "if result=$(revivalctl config set media.enabled true); then exit 1; fi; "
          "printf '%s\\n' \"$result\" | grep -q 'punto di montaggio attivo'")
    SHELL(guest, f"revivalctl config set media.library_root {DATA} && revivalctl config set media.enabled true && "
          r"""revision=$(revivalctl config get media | sed -n 's/.*"revision":"\([0-9a-f]*\)".*/\1/p') && """
          "test -n \"$revision\" && revivalctl config apply media \"$revision\"")
    SHELL(guest, f"mkdir -p {DATA}/Films/mounted && mount -t tmpfs tmpfs {DATA}/Films/mounted && "
          f"! {CONTROL} start && ! pidof minidlnad && umount {DATA}/Films/mounted && "
          f"{CONTROL} start || (cat /run/revival-media/start.log; exit 1)")
    SHELL(guest, "p=$(pidof minidlnad) && grep -Eq '^Uid:[[:space:]]+455([[:space:]]+455){3}$' /proc/$p/status && "
          "grep -E ' /(run/revival-media/jail/)?media/1/Films ro,nosuid,nodev,noexec' /proc/$p/mountinfo")
    change = "install /mnt/upgrade.swu" if args.upgrade else "uninstall media"
    SHELL(guest, f"result=$(revivalctl apps {change}) && exit 1; "
          "printf '%s\n' \"$result\" | grep -q media_stop_required")
    SHELL(guest, "mkdir -p /run/revival-storage-maintenance && "
          "touch /run/revival-storage-maintenance/active && "
          f"{CONTROL} index | grep -q '\"defer_reason\":\"maintenance\"'")
    SHELL(guest, "rm /run/revival-storage-maintenance/active && "
          "/usr/sbin/revival-media tick && "
          "for n in $(seq 1 30); do test -s /var/lib/revival-state/apps/data/media/last-index && break; sleep 1; done; "
          f"{CONTROL} status && test -s /var/lib/revival-state/apps/data/media/last-index")
    stream_check(port)
    catalog_command = "/usr/sbin/revival-media catalog"
    output = SHELL(guest, catalog_command)
    catalog = next(json.loads(line) for line in output.splitlines() if line.startswith("{"))
    assert catalog["address"] == "10.0.2.15" and catalog["port"] == 8200 and catalog["next"] is None
    items = catalog["items"]
    assert {item["name"] for item in items} == {"avc.mp4", "another.mp4", "av1.mkv", "hevc.mkv", "video.ts"}
    for item in items:
        assert item["mime"].startswith("video/")
        suffix = ".mp4" if item["mime"] == "video/mp4" else ""
        status, headers, body = request(port, f"/MediaItems/{item['id']}{suffix}", headers={"Range": "bytes=0-31"})
        assert status == 206 and headers["Content-Type"] == item["mime"] and len(body) == 32
    print("PASS MP4, Matroska and MPEG-TS catalog URLs return the original content type and HTTP Range", flush=True)
    avc = next(item for item in items if item["name"] == "avc.mp4")
    stream_during_raid_check(guest, port, f"/MediaItems/{avc['id']}.mp4")
    output = SHELL(guest, f"{catalog_command} {items[0]['id']}")
    next_page = next(json.loads(line) for line in output.splitlines() if line.startswith("{"))
    assert next_page["items"] == items[1:]
    SHELL(guest, f"! {catalog_command} '-1'")
    SHELL(guest, f"{CONTROL} stop && ! pidof minidlnad")
    SHELL(guest, f"! {catalog_command}")
    if args.upgrade:
        SHELL(guest, f"revivalctl apps install /mnt/upgrade.swu && {CONTROL} start")
        if args.scanner_upgrade:
            SHELL(guest, "grep -Fx scanner /run/revival-apps/media/payload/.background && "
                  f"{CONTROL} index && "
                  "for n in $(seq 1 30); do test ! -f /run/revival-media/index-request && break; sleep 1; done; "
                  "test ! -f /run/revival-media/index-request && "
                  "grep -Fx 'background scanner nice=15' /run/revival-media/start.log && "
                  "awk '$19==0 {ok=1} END{exit !ok}' /proc/$(pidof minidlnad)/stat")
            print("PASS schema 2 launcher delivers nice +15 to the scanner while serving at nice 0", flush=True)
        upgraded = SHELL(guest, catalog_command)
        assert next(json.loads(line) for line in upgraded.splitlines() if line.startswith("{"))["items"] == items
        SHELL(guest, f"{CONTROL} stop && revivalctl apps rollback media")
        if args.scanner_upgrade:
            SHELL(guest, f"{CONTROL} start && test ! -e /run/revival-apps/media/payload/.background && {CONTROL} stop")
        print("PASS signed upgrade starts and preserves catalog IDs before rollback", flush=True)
    SHELL(guest, f"{CONTROL} start && {CONTROL} status | grep -q '\"running\":true.*\"indexed\":{{\"audio\":1,\"video\":5,\"photos\":0}}' && "
          f"{CONTROL} stop && revivalctl apps uninstall media && test -s {DATA}/Films/avc.mp4 && "
          "test -d /var/lib/revival-state/apps/data/media/catalog && "
          f"umount {DATA} && mdadm --stop /dev/md0 && sync")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("qemu", "root", "state", "kernel", "dtb", "package", "console"):
        parser.add_argument("--" + name, type=lambda value: Path(value).absolute(), required=True)
    parser.add_argument("--upgrade", type=Path, help="optional second version signed by the guest's trusted test key")
    parser.add_argument("--scanner-upgrade", action="store_true", help="verify schema 1 to scanner=background")
    parser.add_argument("--fixture-trust", type=Path, help="guest-only read-only bind of an ephemeral test public key")
    args = parser.parse_args()
    if args.scanner_upgrade and not args.upgrade:
        parser.error("--scanner-upgrade requires --upgrade")
    with tempfile.TemporaryDirectory(prefix="revival-media-arm-") as directory, args.console.open("w") as console:
        work = Path(directory)
        system = work / "system.raw"
        RELEASE["make_disk"](args.root, args.state, system)
        volume = fixture(work, args)
        port = RELEASE["free_local_port"]()
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot", "-audio", "none",
                   "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:8200",
                   "-device", "rtl8139,netdev=lab,romfile=", "-kernel", str(args.kernel), "-dtb", str(args.dtb),
                   "-drive", f"file={system},if=scsi,format=raw",
                   "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1"]
        for label in ("a", "b"):
            member = work / f"raid-{label}.raw"
            with member.open("xb") as file:
                file.truncate(5 * GIB)
            command += ["-drive", f"file={member},if=scsi,format=raw"]
        command += ["-drive", f"file={volume},if=scsi,format=raw,readonly=on"]
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=90)
        guest.logfile_read = console
        try:
            guest.expect(r"# $")
            verify(guest, port, args)
        finally:
            guest.close(force=True)
        RELEASE["check_root"](args.root, system)
    when_tested = ", upgrade and rollback" if args.upgrade else ""
    print(f"PASS ARM926 signed install, protected indexing, stop and uninstall{when_tested}")


if __name__ == "__main__":
    main()
