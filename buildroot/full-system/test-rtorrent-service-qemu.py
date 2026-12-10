#!/usr/bin/env python3
"""Qualify the opt-in rTorrent lifecycle with ARM926 and synthetic disks."""

import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

import pexpect


HERE = Path(__file__).resolve().parent
release = runpy.run_path(str(HERE / "test-release-qemu.py"))
shell = runpy.run_path(str(HERE.parent / "phase5/test-services-qemu.py"))["shell"]
SERVICE = "/etc/init.d/S53revival-rtorrent"
RUNTIME = "/run/revival-rtorrent"
STATE = "/var/lib/revival-state"
OPT_IN = STATE + "/rtorrent-autostart"
SESSION = STATE + "/rtorrent/managed-session"
NAMED_SESSION = STATE + "/rtorrent/sessions/media"
PREFERENCES = STATE + "/rtorrent-preferences"
SETTINGS = STATE + "/rtorrent-settings"
TEST_PEER_PORT = 59872
TEST_DHT_PORT = TEST_PEER_PORT
TEST_SEPARATE_DHT_PORT = 59878
DATA = "/srv/revival/data"
TEST_DISK_UUID = "ae911224-ff8c-469b-86a7-abe7ef30458a"
RAID_COMMAND = "/usr/sbin/revival-raid-read-write"
THERMAL_FIXTURE = '#!/bin/sh\n[ "$#:${1:-}" = 1:ready ]\n'


def stage(root, work, web_stage=None):
    copied = work / "fixture.ext4"
    shutil.copyfile(root, copied)
    thermal = work / "fixture-thermal"
    thermal.write_text(THERMAL_FIXTURE)
    disk_uuid = work / "downloads-uuid"
    disk_uuid.write_text(TEST_DISK_UUID + "\n")
    commands = work / "stage.debugfs"
    commands.write_text(
        "rm /root/.ssh/authorized_keys\nrm /etc/dropbear/host_key\n"
        "rm /usr/sbin/revival-rtorrent\n"
        f"write {HERE / 'revival-rtorrent'} /usr/sbin/revival-rtorrent\n"
        "set_inode_field /usr/sbin/revival-rtorrent mode 0100755\n"
        "rm /usr/lib/revival/config-data-policy.sh\n"
        f"write {HERE / 'config/data-policy.sh'} /usr/lib/revival/config-data-policy.sh\n"
        "rm /usr/lib/revival/rtorrent-network.sh\n"
        f"write {HERE / 'rtorrent-network.sh'} /usr/lib/revival/rtorrent-network.sh\n"
        "rm /usr/libexec/revival/network-native\n"
        f"write {HERE / 'network-native'} /usr/libexec/revival/network-native\n"
        "set_inode_field /usr/libexec/revival/network-native mode 0100755\n"
        "rm /usr/lib/revival/service-recovery.sh\n"
        f"write {HERE / 'service-recovery.sh'} /usr/lib/revival/service-recovery.sh\n"
        "rm /usr/sbin/revival-supervise\n"
        f"write {HERE / 'revival-supervise'} /usr/sbin/revival-supervise\n"
        "set_inode_field /usr/sbin/revival-supervise mode 0100755\n"
        f"write {HERE / 'revival-raid-read-write'} {RAID_COMMAND}\n"
        f"set_inode_field {RAID_COMMAND} mode 0100755\n"
        "rm /usr/sbin/revival-thermal\n"
        f"write {thermal} /usr/sbin/revival-thermal\n"
        "set_inode_field /usr/sbin/revival-thermal mode 0100755\n"
        f"symlink {SERVICE} /usr/sbin/revival-rtorrent\n"
        f"write {disk_uuid} /etc/revival/rtorrent-uuid\n"
    )
    if web_stage:
        with commands.open("a") as script:
            for path in sorted(web_stage.glob("usr/lib/libxmlrpc*")) + [
                web_stage / "usr/bin/rtorrent", web_stage / "usr/sbin/revival-torrents",
            ]:
                target = "/" + str(path.relative_to(web_stage))
                mode = "0100755"
                script.write(f"rm {target}\nwrite {path} {target}\nset_inode_field {target} mode {mode}\n")
    subprocess.run(["debugfs", "-w", "-f", commands, copied], check=True, capture_output=True)
    return copied


def verify_guest(guest, web_stage=False):
    shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
          "ip link set lo up && ip link set eth0 up && ip addr add 192.0.2.15/24 dev eth0 && "
          "! ip -4 route show | grep -q '^default ' && "
          "(umask 077; printf '%s\\n' 'eth0 192.0.2.15 dhcp' >/run/interface) && /usr/sbin/revival-state start")
    shell(guest, f"test ! -e {OPT_IN} && {SERVICE} start && ! {SERVICE} status && test ! -e {RUNTIME}")
    shell(guest, f"{SERVICE} network-status | grep -Fq '\"running\":false,\"peer_tcp\":[]'")
    shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb /dev/sdc && "
          f"mkfs.ext4 -q /dev/md0 && mount -o errors=remount-ro /dev/md0 {DATA} && mkdir {DATA}/allowed {DATA}/unrelated && "
          f"chown 1000:1000 {DATA}/allowed {DATA}/unrelated")
    shell(guest, 'array=$(mdadm --detail --export /dev/md0 | sed -n "s/^MD_UUID=//p") && '
          "fs=$(blkid /dev/md0 | cut -d '\"' -f2) && "
          f'(umask 077; printf "%s %s %s\\n" "$array" "$fs" allowed >{STATE}/rtorrent-raid; '
          f'printf "enable\\n" >{OPT_IN}) && ! {SERVICE} start && ! pidof rtorrent && test ! -e {SESSION}')
    shell(guest, 'sequence=$(cat /sys/class/block/md0/diskseq) && device=$(cat /sys/class/block/md0/dev) && '
          f'mount_id=$(awk \'$5=="{DATA}" {{print $1}}\' /proc/self/mountinfo) && '
          'printf "%s %s %s %s %s\\n" "$sequence" "$device" "$array" "$fs" "$mount_id" '
          f">/run/revival-raid-write.owner && {RAID_COMMAND} status && chmod 0644 {OPT_IN} && "
          f"! {SERVICE} start && ! pidof rtorrent && "
          f"test ! -e {SESSION} && chmod 0600 {OPT_IN}")
    shell(guest, f"mkdir -p {STATE}/rtorrent/production-session && chmod 0700 {STATE}/rtorrent/production-session && "
          f"chown 1000:1000 {STATE}/rtorrent/production-session && touch {STATE}/rtorrent/production-session/old-marker && "
          f"{SERVICE} start && {SERVICE} status && test -f {SESSION}/rtorrent.lock && test ! -e {SESSION}/old-marker")
    shell(guest, "pid=$(pidof rtorrent) && ! tr '\\000' '\\n' </proc/$pid/cmdline | "
          "grep -Eq '^(dht\\.|schedule2=revival_dht_)' && "
          "! grep -q '0F0200C0:1AE1' /proc/net/udp")
    shell(guest, "expected=0; if grep -Fxq mv-sha1-default /etc/revival/rtorrent-cesa-driver; then expected=1; fi; "
          f"pid=$(pidof rtorrent) && grep -Eq '^Uid:[[:space:]]+1000([[:space:]]+1000){{3}}$' /proc/$pid/status && "
          f"test \"$(readlink /proc/$pid/root)\" = {RUNTIME}/jail && "
          "tr '\\000' '\\n' </proc/$pid/environ | grep -Fxq \"REVIVAL_LIBTORRENT_CESA=$expected\" && "
          f"test \"$(readlink /proc/$pid/fd/0)\" = /dev/null && {SERVICE} start && test \"$(pidof rtorrent)\" = \"$pid\" && "
          f"! flock -n {RUNTIME}/lock true && {RAID_COMMAND} status && "
          f"! {RAID_COMMAND} disable && ! /usr/sbin/revival-rtorrent production 1")
    if web_stage:
        helper = "/usr/sbin/revival-torrents"
        scgi = RUNTIME + "/control/scgi.sock"
        shell(guest, f"test -S {scgi} && ls -ldn {scgi} | grep -q '^srwx------.*1000' && "
              f"{helper} list | grep -F '{{\"torrents\":[],\"truncated\":false,\"next_offset\":null' && "
              f"! su -s /bin/sh revival -c '{helper} list' && "
              f"test {scgi} -ef {RUNTIME}/jail{scgi} && "
              f"{SERVICE} network-status | grep -Fq '\"state\":\"local-socket\",\"path\":\"{scgi}\"'")
    shell(guest, f"chroot {RUNTIME}/jail /bin/su -s /bin/sh revival -c '"
          f"printf allowed >{DATA}/allowed/probe && ! (printf escaped >{DATA}/unrelated/probe) 2>/dev/null' && "
          f"grep -qx allowed {DATA}/allowed/probe && test ! -e {DATA}/unrelated/probe")
    md = "/sys/class/block/md0/md"
    shell(guest, f"cd {md} && grep -Fx max sync_max && echo 2048 >sync_max && "
          "old=$(pidof rtorrent) && echo check >sync_action && grep -Fx check sync_action && "
          f"{SERVICE} status && test \"$(pidof rtorrent)\" = \"$old\" && cd /")
    shell(guest, "/usr/sbin/revival-supervise maintenance")
    shell(guest, f"old=$(pidof rtorrent) && kill -KILL \"$old\" && "
          f"for attempt in 1 2 3 4 5; do test -e {RUNTIME}/managed.pid || break; sleep 1; done; "
          f"test ! -e {RUNTIME}/managed.pid && "
          "/usr/sbin/revival-supervise check && ! pidof rtorrent && /usr/sbin/revival-supervise resume && "
          "/usr/sbin/revival-supervise status | grep -Fx raid=checking && "
          f"! pidof rtorrent && test ! -e {RUNTIME}/recovery-attempts && ! {SERVICE} start && "
          f"cd {md} && echo idle >sync_action && echo max >sync_max && cd / && "
          "/usr/sbin/revival-supervise check && /usr/sbin/revival-supervise status | grep -Fx rtorrent=retry-started && "
          f"{SERVICE} status && test \"$(pidof rtorrent)\" != \"$old\" && "
          f"test \"$(cat {RUNTIME}/recovery-attempts)\" = 1 && {RAID_COMMAND} status")
    print("PASS live rTorrent status during an MD check and crash recovery deferred until idle")
    shell(guest, f"{SERVICE} stop && result=0 && {{ {SERVICE} recover || result=$?; }} && "
          f"test \"$result\" = 3 && ! pidof rtorrent && {SERVICE} start && {SERVICE} status")
    shell(guest, f"rm {OPT_IN} && {SERVICE} stop && {SERVICE} stop && ! {SERVICE} status && ! pidof rtorrent && "
          f"test ! -e {RUNTIME}/managed.pid && test ! -e {SESSION}/rtorrent.lock && "
          f"test -f {STATE}/rtorrent/production-session/old-marker && ! grep -q ' {RUNTIME}/jail' /proc/self/mountinfo && "
          f"flock -n {RUNTIME}/lock true")
    if web_stage:
        shell(guest, "code=0; /usr/sbin/revival-torrents list || code=$?; test \"$code\" = 3")
    shell(guest, f"(umask 077; printf 'enable\\n' >{OPT_IN}; "
          f"printf 'download_subdir\\tcomplete\\nupload_slots\\t8\\ndownload_slots\\t12\\n' >{PREFERENCES}) && "
          f"! {SERVICE} start && ! pidof rtorrent && test ! -e {SESSION}/rtorrent.lock")
    shell(guest, f"ln -s {DATA}/allowed {DATA}/allowed/complete && "
          f"! {SERVICE} start && ! pidof rtorrent && test ! -e {SESSION}/rtorrent.lock && "
          f"rm {DATA}/allowed/complete && mkdir {DATA}/allowed/complete && "
          f"chown 1000:1000 {DATA}/allowed/complete")
    for port in (8443, 2222, TEST_PEER_PORT):
        shell(guest, f"(umask 077; printf 'upload_kib\\t0\\ndownload_kib\\t0\\nlisten_port\\t{port}\\n' >{SETTINGS})")
        if port != TEST_PEER_PORT:
            shell(guest, f"! {SERVICE} start && ! pidof rtorrent && test ! -e {SESSION}/rtorrent.lock")
    shell(guest, f"{SERVICE} start && {SERVICE} status")
    socket_match = f'''$2 ~ /0F0200C0:{TEST_PEER_PORT:04X}$/ && $4=="0A" {{print $10}}'''
    shell(guest, f"inode=$(awk '{socket_match}' /proc/net/tcp /proc/net/tcp6) && test -n \"$inode\" && "
          f"{SERVICE} config-owns-peer-socket \"$inode\" && ! {SERVICE} config-owns-peer-socket 1")
    shell(guest, f"{SERVICE} network-status | tee /run/torrent-network.json && grep -Fq "
          f"'\"running\":true,\"peer_tcp\":[{{\"address\":\"192.0.2.15\",\"port\":{TEST_PEER_PORT}}}],"
          "\"dht\":{\"state\":\"disabled\",\"address\":null,\"port\":null' /run/torrent-network.json")
    shell(guest, f"pid=$(pidof rtorrent) && tr '\\000' '\\n' </proc/$pid/cmdline >/run/rtorrent-argv && "
          f"grep -Fxq '{DATA}/allowed/complete' /run/rtorrent-argv && "
          "grep -Fxq throttle.max_uploads.global.set=8 /run/rtorrent-argv && "
          "grep -Fxq throttle.max_downloads.global.set=12 /run/rtorrent-argv && "
          f"test -e {RUNTIME}/jail{DATA}/allowed/probe && test ! -e {RUNTIME}/jail{DATA}/unrelated && "
          f"{SERVICE} stop && test ! -e {SESSION}/rtorrent.lock")
    shell(guest, f"touch {SESSION}/previous-session && "
          f"(umask 077; printf 'listen_port_end\\t{TEST_PEER_PORT + 4}\\nbind_interface\\teth1\\n"
          f"max_connections\\t256\\nsession_subdir\\tmedia\\n' >>{PREFERENCES}) && "
          f"! {SERVICE} start && ! test -e {NAMED_SESSION} && "
          f"sed -i 's/eth1/eth0/' {PREFERENCES} && mkdir -m 0700 {STATE}/rtorrent/sessions && "
          f"ln -s {SESSION} {NAMED_SESSION} && ! {SERVICE} start && rm {NAMED_SESSION}")
    shell(guest, f"{SERVICE} start && {SERVICE} status && test -f {NAMED_SESSION}/rtorrent.lock && "
          f"test ! -e {SESSION}/rtorrent.lock && test -f {SESSION}/previous-session && "
          f"test ! -e {RUNTIME}/jail{RUNTIME}/session/previous-session && "
          "pid=$(pidof rtorrent) && tr '\\000' '\\n' </proc/$pid/cmdline >/run/rtorrent-argv && "
          f"grep -Fxq 'network.port_range.set={TEST_PEER_PORT}-{TEST_PEER_PORT + 4}' /run/rtorrent-argv && "
          "grep -Fxq network.max_open_sockets.set=256 /run/rtorrent-argv && "
          f"inode=$(awk '{socket_match}' /proc/net/tcp /proc/net/tcp6) && "
          f"{SERVICE} config-owns-peer-socket \"$inode\" && {SERVICE} stop && "
          f"test ! -e {NAMED_SESSION}/rtorrent.lock")
    exact_dht = f'''$2 ~ /0F0200C0:{TEST_DHT_PORT:04X}$/ {{print $10}}'''
    shell(guest, f"(umask 077; printf 'dht_port\\t{TEST_DHT_PORT}\\n' >>{PREFERENCES}) && "
          f"{SERVICE} start && {SERVICE} status")
    shell(guest, f"{SERVICE} network-status | grep -F "
          f"'\"dht\":{{\"state\":\"listening\",\"address\":\"192.0.2.15\",\"port\":{TEST_DHT_PORT},\"nodes\":null}}'")
    shell(guest, f"pid=$(pidof rtorrent) && tr '\\000' '\\n' </proc/$pid/cmdline >/run/rtorrent-argv && "
          f"grep -Fxq 'dht.port.set={TEST_DHT_PORT}' /run/rtorrent-argv && "
          "grep -Fxq 'dht.mode.set=on' /run/rtorrent-argv && "
          "grep -Fxq 'schedule2=revival_dht_transmission,2,0,dht.add_node=dht.transmissionbt.com:6881' /run/rtorrent-argv && "
          "grep -Fxq 'schedule2=revival_dht_libtorrent,5,0,dht.add_node=dht.libtorrent.org:25401' /run/rtorrent-argv && "
          f"tcp_inode=$(awk '{socket_match}' /proc/net/tcp /proc/net/tcp6) && test -n \"$tcp_inode\" && "
          f"udp_inode=$(awk '{exact_dht}' /proc/net/udp /proc/net/udp6) && test -n \"$udp_inode\" && "
          "test \"$tcp_inode\" != \"$udp_inode\" && "
          f"{SERVICE} config-owns-peer-socket \"$tcp_inode\" && {SERVICE} config-owns-peer-socket \"$udp_inode\"")
    shell(guest, f"{SERVICE} stop && test -z \"$(awk '{socket_match}' /proc/net/tcp /proc/net/tcp6)\" && "
          f"test -z \"$(awk '{exact_dht}' /proc/net/udp /proc/net/udp6)\" && "
          f"sed -i 's/^dht_port.*/dht_port\\t{TEST_SEPARATE_DHT_PORT}/' {PREFERENCES} && {SERVICE} start && {SERVICE} status")
    shell(guest, f"{SERVICE} network-status | grep -F "
          f"'\"dht\":{{\"state\":\"listening\",\"address\":\"192.0.2.15\",\"port\":{TEST_SEPARATE_DHT_PORT},\"nodes\":null}}' && "
          f"{SERVICE} stop && "
          f"sed -i '/^dht_port/d' {PREFERENCES}")
    shell(guest, f"sed -i 's/session_subdir.*/session_subdir\\t/' {PREFERENCES} && {SERVICE} start && "
          f"test -f {RUNTIME}/jail{RUNTIME}/session/previous-session && {SERVICE} stop && "
          f"rm {PREFERENCES} {SETTINGS} {OPT_IN} && test ! -e {SESSION}/rtorrent.lock")
    shell(guest, "expected=0; if grep -Fxq mv-sha1-default /etc/revival/rtorrent-cesa-driver; then expected=1; fi; "
          f"(umask 077; printf 'enable\\n' >{OPT_IN}) && test ! -e {STATE}/rtorrent-cesa && "
          f"{SERVICE} start && pid=$(pidof rtorrent) && "
          "tr '\\000' '\\n' </proc/$pid/environ | grep -Fxq \"REVIVAL_LIBTORRENT_CESA=$expected\" && "
          f"{SERVICE} stop && (umask 077; printf 'disable\\n' >{STATE}/rtorrent-cesa-software) && "
          f"{SERVICE} start && pid=$(pidof rtorrent) && "
          "tr '\\000' '\\n' </proc/$pid/environ | grep -Fxq REVIVAL_LIBTORRENT_CESA=0 && "
          f"{SERVICE} stop")
    shell(guest, "expected=0; if [ -r /etc/revival/rtorrent-cesa-driver ]; then expected=1; fi; "
          f"rm {STATE}/rtorrent-cesa-software && (umask 077; printf 'enable\\n' >{STATE}/rtorrent-cesa) && "
          f"{SERVICE} start && pid=$(pidof rtorrent) && "
          "tr '\\000' '\\n' </proc/$pid/environ | grep -Fxq \"REVIVAL_LIBTORRENT_CESA=$expected\" && "
          f"{SERVICE} stop && rm {OPT_IN} {STATE}/rtorrent-cesa")
    shell(guest, f"(sleep 2; pid=$(pidof rtorrent) && {SERVICE} stop && test \"$(pidof rtorrent)\" = \"$pid\" && "
          "touch /run/manual-instance-untouched) & "
          "/usr/sbin/revival-rtorrent production 5 && ! pidof rtorrent && test -f /run/manual-instance-untouched && "
          f"test ! -e {STATE}/rtorrent/production-session/rtorrent.lock && umount {DATA} && mdadm --stop /dev/md0")
    disk = "/srv/revival/torrents"
    shell(guest, f"mkfs.ext4 -q -U {TEST_DISK_UUID} /dev/sdd && mount -o rw,nosuid,nodev,noexec /dev/sdd {disk} && "
          f"mkdir {disk}/downloads && chown 1000:1000 {disk}/downloads && /usr/sbin/revival-rtorrent run 2 && "
          f"! pidof rtorrent && test -d {STATE}/rtorrent/session && test ! -e {STATE}/rtorrent/session/rtorrent.lock && "
          f"! grep -q ' {RUNTIME}/session ' /proc/self/mountinfo && umount {disk}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for path in ("root", "state", "qemu", "kernel", "dtb", "console"):
        parser.add_argument("--" + path, type=lambda value: Path(value).resolve(), required=True)
    parser.add_argument("--web-stage", type=lambda value: Path(value).resolve(strict=True),
                        help="root overlay produced by apps/rtorrent/web/stage-arm.sh")
    args = parser.parse_args()
    os.umask(0o077)
    with tempfile.TemporaryDirectory(prefix="revival-rtorrent-arm-") as directory, args.console.open("w") as console:
        work = Path(directory)
        root = stage(args.root, work, args.web_stage)
        system = work / "system.raw"
        release["make_disk"](root, args.state, system)
        command = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot", "-audio", "none",
                   "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile=",
                   "-kernel", str(args.kernel), "-dtb", str(args.dtb),
                   "-drive", f"file={system},if=scsi,format=raw",
                   "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1"]
        for label in ("member-a", "member-b", "test-downloads"):
            disk = work / f"fixture-{label}.raw"
            with disk.open("xb") as raw:
                raw.truncate(32 * 1024**2)
            command += ["-drive", f"file={disk},if=scsi,format=raw"]
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=60)
        guest.logfile_read = console
        try:
            guest.expect(r"# $")
            verify_guest(guest, bool(args.web_stage))
            shell(guest, "grep -q ' / ext4 ro,[^ ]*norecovery ' /proc/mounts && sync")
        finally:
            guest.close(force=True)
        release["check_root"](root, system)
    print("PASS ARM daemon on synthetic RAID, peer TCP and DHT UDP on the same number, legacy distinct ports and orderly stop")


if __name__ == "__main__":
    main()
