#!/usr/bin/env python3
"""Qualification on disposable QEMU media. Optional Debian Samba-only fallback."""

import argparse
import hashlib
import os
from pathlib import Path
import secrets
import shlex
import socket
import struct
import subprocess
import tempfile

import pexpect


def port_on_loopback():
    with socket.create_server(("127.0.0.1", 0)) as sock:
        return sock.getsockname()[1]


def shell(guest, instruction, *, password=None):
    log = guest.logfile_read
    if password:
        guest.logfile_read = None
    try:
        guest.sendline(instruction + "; printf '\\nREVIVAL_SERVICE_RC_%d\\n' $?")
        try:
            guest.expect(r"\r*\nREVIVAL_SERVICE_RC_(\d+)\r*\n", timeout=40)
        except pexpect.ExceptionPexpect:
            if password:
                raise RuntimeError("guest smbpasswd did not complete") from None
            raise
        if guest.match.group(1) != "0":
            if password:
                detail = guest.before.replace(password, "<redacted>")
                raise RuntimeError("guest smbpasswd failed: " + detail[-800:])
            raise RuntimeError("guest command failed: " + instruction)
        return guest.before
    finally:
        guest.logfile_read = log


def put_text(guest, path, text):
    lines = text.splitlines()
    target = shlex.quote(path)
    shell(guest, ": >" + target)
    for offset in range(0, len(lines), 4):
        chunk = " ".join(shlex.quote(line) for line in lines[offset:offset + 4])
        shell(guest, "printf '%s\\n' " + chunk + " >>" + target)


def configure_samba(guest, root_prefix, chroot_prefix, work):
    base = "/tmp/revival-samba"
    config = base + "/smb.conf"
    share = base + "/share"
    shell(guest, f"mkdir -p {root_prefix}{base}/private {root_prefix}{share} {root_prefix}/run/samba && "
          f"printf '%s\\n' 'revival:x:23456:23456:Fixture:/nonexistent:/bin/false' >>{root_prefix}/etc/passwd && "
          f"printf '%s\\n' 'revival:x:23456:' >>{root_prefix}/etc/group && chown 23456:23456 {root_prefix}{share}")
    put_text(guest, root_prefix + config, f"""
[global]
workgroup = WORKGROUP
server role = standalone server
server min protocol = SMB3_11
server max protocol = SMB3_11
server smb encrypt = required
smb ports = 445
disable netbios = yes
interfaces = eth0
bind interfaces only = yes
passdb backend = tdbsam
private dir = {base}/private
state directory = {base}
cache directory = {base}
lock directory = {base}
pid directory = {base}
log file = {base}/smb.log
[fixture]
path = {share}
valid users = revival
read only = no
""".lstrip())
    password = secrets.token_hex(20)
    shell(
        guest, f"printf '%s\\n%s\\n' {password} {password} | {chroot_prefix} smbpasswd -c {config} -s -a revival",
        password=password,
    )
    shell(guest, f"{chroot_prefix} smbd -V && {chroot_prefix} testparm -s {config}")
    shell(guest, f"{chroot_prefix} smbd -s {config} -D && sleep 2")
    auth = work / "smb-auth"
    auth.write_text(f"username=revival\npassword={password}\n")
    auth.chmod(0o600)
    return auth


def test_samba(guest, host_port, smbclient, auth, root_prefix=''):
    fixture = auth.parent / "fixture.bin"
    download = auth.parent / "fixture.returned"
    fixture.write_bytes(bytes(range(256)) * 512)
    connection = [smbclient, "-s", "/dev/null", "//127.0.0.1/fixture", "-p", str(host_port), "-A", str(auth)]
    dialect = ["--option=client min protocol=SMB3_11", "--option=client max protocol=SMB3_11"]
    smb2 = subprocess.run(
        connection + ["--option=client min protocol=SMB2_10", "--option=client max protocol=SMB2_10",
                      "--client-protection=encrypt", "-c", "ls"],
        capture_output=True, text=True, timeout=30,
    )
    assert smb2.returncode != 0, "SMB2 dialect unexpectedly worked"
    result = subprocess.run(
        connection + dialect + ["--client-protection=encrypt", "-c", f"put {fixture} sample.bin; get sample.bin {download}"],
        capture_output=True, text=True, timeout=40,
    )
    if result.returncode:
        shell(guest, f"ps | grep '[s]mbd'; netstat -lnt; cat {root_prefix}/tmp/revival-samba/smb.log 2>/dev/null || :")
        raise RuntimeError(result.stdout + result.stderr)
    assert fixture.read_bytes() == download.read_bytes(), result.stdout + result.stderr
    print("SMB2 dialect rejected")
    print("SMB 3.1.1, encryption required, round trip SHA-256", hashlib.sha256(download.read_bytes()).hexdigest())
    shell(guest, "ps | grep '[s]mbd'; for p in $(pidof smbd); do grep '^VmRSS:' /proc/$p/status; done")
    shell(guest, "grep -E '^(MemTotal|MemAvailable):' /proc/meminfo")


def test_owner_samba(guest, host_port, smbclient, work):
    buildroot = Path(__file__).resolve().parents[1]
    repo = buildroot.parent
    shell(guest, "mkdir -p /etc/revival /run/revival-smb/private /run/revival-smb/state /srv/revival/data")
    for source, destination in (
        (buildroot / "full-system/smb-read-only.conf", "/etc/revival/smb-read-only.conf"),
        (buildroot / "full-system/revival-smb-read-only", "/tmp/revival-smb-read-only"),
        (buildroot / "full-system/revival-state", "/usr/sbin/revival-state"),
        (repo / "recovery/firstboot-qualification/network-common", "/etc/revival/network-common"),
    ):
        put_text(guest, destination, source.read_text())
    shell(guest, "! sh /tmp/revival-smb-read-only start && ! pidof smbd")
    shell(guest, "addgroup -g 1000 revival && adduser -D -H -s /bin/false -G revival -u 1000 revival")
    shell(guest, "mkfs.ext4 -q /dev/sdb && mount /dev/sdb /srv/revival/data && "
          "printf '%s\\n' 'owned content' >/srv/revival/data/known && "
          "chmod 0644 /srv/revival/data/known && umount /srv/revival/data && "
          "mount -t ext4 -o ro,noload /dev/sdb /srv/revival/data")
    shell(guest, "ip -4 addr show eth0 | grep -q 10.0.2.15 && printf '%s\\n' 'eth0 10.0.2.15 dhcp' >/run/interface")
    password = secrets.token_hex(20)
    shell(
        guest, f"printf '%s\\n%s\\n' {password} {password} | smbpasswd -c /etc/revival/smb-read-only.conf -s -a revival",
        password=password,
    )
    refused = shell(guest, "chmod 0755 /usr/sbin/revival-state && "
                    "printf '%s\\n' 00000000-0000-0000-0000-000000000001 >/etc/revival/state-uuid && "
                    "! sh /tmp/revival-smb-read-only start && ! pidof smbd && "
                    "mv /etc/revival/state-uuid /tmp/refused-state-uuid")
    assert "Revival state:" in refused, "configured state refusal must come from the state validator"
    shell(guest, "sh /tmp/revival-smb-read-only start && sleep 2 && pidof smbd")
    auth = work / "owner-auth"
    auth.write_text(f"username=revival\npassword={password}\n")
    auth.chmod(0o600)
    common = [smbclient, "-s", "/dev/null", "//127.0.0.1/data", "-p", str(host_port), "--client-protection=encrypt"]
    anonymous = subprocess.run(common + ["-N", "-U", "%", "-c", "ls"], capture_output=True, timeout=20)
    assert anonymous.returncode != 0, "anonymous access unexpectedly accepted"
    returned = work / "owner-result"
    subprocess.run(common + ["-A", str(auth), "-c", f"get known {returned}"], check=True, timeout=20)
    assert returned.read_bytes() == b"owned content\n"
    forbidden = subprocess.run(
        common + ["-A", str(auth), "-c", f"put {returned} forbidden"], capture_output=True, timeout=20
    )
    assert forbidden.returncode != 0 and b"ACCESS_DENIED" in forbidden.stdout + forbidden.stderr
    shell(guest, "test ! -e /srv/revival/data/forbidden")
    print("Single-owner Samba: missing mount, invalid state, guests and writes denied, authenticated read PASS")


def verify_encryption(capture):
    data = capture.read_bytes()
    assert data[:4] in (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4"), "unknown PCAP byte order"
    endian = "<" if data[0] == 0xD4 else ">"
    assert struct.unpack_from(endian + "I", data, 20)[0] == 1, "expected Ethernet capture"
    offset = 24
    server_frames = client_frames = 0
    while offset + 16 <= len(data):
        _, _, captured, _ = struct.unpack_from(endian + "IIII", data, offset)
        offset += 16
        frame = data[offset:offset + captured]
        offset += captured
        if len(frame) < 54 or frame[12:14] != b"\x08\x00" or frame[23] != 6:
            continue
        tcp = 14 + (frame[14] & 15) * 4
        if tcp + 20 > len(frame):
            continue
        source, destination = struct.unpack_from("!HH", frame, tcp)
        payload = tcp + (frame[tcp + 12] >> 4) * 4
        # Direct TCP SMB starts with a four-byte length prefix.
        if frame[payload + 4:payload + 8] != b"\xfdSMB":
            continue
        server_frames += source == 445
        client_frames += destination == 445
    assert server_frames and client_frames, "encrypted SMB3 transform frames absent"
    assert bytes(range(256)) not in data, "the synthetic payload was visible on the wire"
    print(f"SMB3 encrypted transform frames: client={client_frames} server={server_frames}")


def test_storage_and_nfs(guest):
    shell(guest, "test -b /dev/sdb && test -b /dev/sdc && ! grep -q '^md[0-9]' /proc/mdstat")
    shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb /dev/sdc")
    shell(guest, "mkdir -p /tmp/data /tmp/copy /tmp/nfs-read && mkfs.ext4 -q /dev/md0 && mount /dev/md0 /tmp/data")
    shell(guest, "printf '%s\\n' revival-fixture > /tmp/data/file && chmod 640 /tmp/data/file")
    shell(guest, "rsync -a --checksum /tmp/data/ /tmp/copy/ && cmp /tmp/data/file /tmp/copy/file && test \"$(ls -ld /tmp/copy/file | cut -c1-10)\" = -rw-r----- && chmod 644 /tmp/data/file")
    shell(guest, "cat /proc/mdstat; smartctl --version | head -1; smartctl -i -d scsi /dev/sdb || :")
    print("RAID1 virtual disks, ext4 and rsync checksum/permissions PASS")

    shell(guest, "printf '%s\\n' '/tmp/data 127.0.0.1(ro,no_subtree_check,fsid=43)' > /etc/exports")
    shell(guest, "mkdir /tmp/data/write-probe && chmod 777 /tmp/data/write-probe")
    shell(guest, "sh /usr/lib/revival/manual-init/S30rpcbind start && sh /usr/lib/revival/manual-init/S60nfs start")
    shell(guest, "/sbin/mount.nfs 127.0.0.1:/tmp/data /tmp/nfs-read -o vers=3,tcp,nolock,rw && "
          "grep -qx revival-fixture /tmp/nfs-read/file")
    shell(guest, "if (printf x >/tmp/nfs-read/write-probe/forbidden) 2>/dev/null; then false; "
          "else test ! -e /tmp/data/write-probe/forbidden; fi")
    print("NFSv3 loopback export, read-only proof PASS")
    shell(guest, "umount /tmp/nfs-read && rpc.nfsd 0 && sh /usr/lib/revival/manual-init/S60nfs stop && "
          "exportfs -f && sh /usr/lib/revival/manual-init/S30rpcbind stop && umount /tmp/data && mdadm --stop /dev/md0")

    shell(guest, "sha256sum /dev/sdb /dev/sdc >/tmp/members.before && "
          "mdadm --examine /dev/sdb /dev/sdc >/tmp/members.detail && "
          "test \"$(grep -c 'Version : 1.0' /tmp/members.detail)\" = 2")
    shell(guest, "mdadm --assemble --readonly /dev/md0 /dev/sdb /dev/sdc && "
          "test \"$(cat /sys/block/md0/md/array_state)\" = readonly && "
          "test \"$(cat /sys/block/md0/md/sync_action)\" = idle")
    shell(guest, "mount -t ext4 -o ro,noload /dev/md0 /tmp/data && "
          "grep -q '^/dev/md0 /tmp/data ext4 ro,[^ ]*norecovery' /proc/mounts && "
          "grep -qx revival-fixture /tmp/data/file && "
          "if (printf x >/tmp/data/forbidden) 2>/dev/null; then false; else test ! -e /tmp/data/forbidden; fi")
    shell(guest, "umount /tmp/data && mdadm --stop /dev/md0 && sha256sum -c /tmp/members.before")
    print("MD 1.0 explicit read-only assembly, ext4 ro,noload, both member digests unchanged PASS")


def test_raid_import(guest):
    helper = Path(__file__).resolve().parents[1] / "full-system/revival-raid-read-only"
    put_text(guest, "/tmp/revival-raid-read-only", helper.read_text())
    shell(guest, "mkdir -p /srv/revival/data && test -b /dev/sdb1 && test -b /dev/sdc1 && "
          "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run /dev/sdb1 /dev/sdc1")
    filesystem_uuid = "12345678-1234-1234-1234-123456789012"
    shell(guest, f"mkfs.ext4 -q -U {filesystem_uuid} /dev/md0 && mount /dev/md0 /srv/revival/data && "
          "printf '%s\\n' revival-fixture >/srv/revival/data/file && umount /srv/revival/data && mdadm --stop /dev/md0")
    shell(guest, "array_uuid=$(mdadm --examine --export /dev/sdb1 | sed -n 's/^MD_UUID=//p'); "
          "test -n \"$array_uuid\" && sha256sum /dev/sdb1 /dev/sdc1 >/tmp/members.before")
    command = 'sh /tmp/revival-raid-read-only'
    members = '"$array_uuid" /dev/sdb1 REVIVAL-MEMBER-0 /dev/sdc1 REVIVAL-MEMBER-1'
    sysfs_snapshot = "awk '$5 == \"/sys\"' /proc/self/mountinfo"
    shell(guest, f'{sysfs_snapshot} >/tmp/sysfs.original')
    shell(guest, f"{command} inspect {members} && test ! -e /sys/class/block/md0")
    shell(guest, f"! {command} inspect {members.replace('REVIVAL-MEMBER-0', 'WRONG-SERIAL')} && "
          "test ! -e /sys/class/block/md0")
    shell(guest, f"! {command} mount {members} 22222222-2222-2222-2222-222222222222 && "
          "test ! -e /sys/class/block/md0 && ! grep -q ' /srv/revival/data ' /proc/mounts")
    shell(guest, f"{command} mount {members} {filesystem_uuid} && "
          "grep -qx revival-fixture /srv/revival/data/file && "
          'test "$(cat /sys/class/block/md0/md/array_state)" = readonly && '
          'test "$(cat /sys/class/block/md0/md/sync_action)" = idle')
    shell(guest, f"! {command} mount {members} {filesystem_uuid} && "
          "grep -qx revival-fixture /srv/revival/data/file")
    shell(guest, "if (printf x >/srv/revival/data/forbidden) 2>/dev/null; then false; "
          "else test ! -e /srv/revival/data/forbidden; fi")
    shell(guest, 'umount /srv/revival/data && mdadm --stop /dev/md0 && sha256sum -c /tmp/members.before && '
          f'{sysfs_snapshot} >/tmp/sysfs.after && cmp /tmp/sysfs.original /tmp/sysfs.after')
    print("RAID import: serial and both UUIDs checked, wrong serial and ext4 UUID refused, read-only mount, unchanged members PASS")

    flags = 'nosuid,nodev,noexec,relatime'
    for super_mode, remount in (('ro', 'remount'), ('rw', 'remount,bind')):
        shell(guest, f'mount -o remount,rw,{flags} /sys && mount -o {remount},ro,{flags} /sys && '
              f'{sysfs_snapshot} >/tmp/sysfs.readonly && '
              f'grep -q " /sys ro,{flags} - sysfs .* {super_mode}$" /tmp/sysfs.readonly')
        unchanged = f'{sysfs_snapshot} >/tmp/sysfs.after && cmp /tmp/sysfs.readonly /tmp/sysfs.after'
        shell(guest, f"{command} inspect {members} && {unchanged}")
        shell(guest, f"! {command} mount {members} 22222222-2222-2222-2222-222222222222 >/tmp/import.failed 2>&1 && "
              'grep -q "filesystem UUID mismatch" /tmp/import.failed && '
              'test ! -e /sys/class/block/md0 && test ! -d /run/revival-raid-preview.lock && '
              f'! grep -q " /srv/revival/data " /proc/mounts && {unchanged}')
        shell(guest, f'{command} mount {members} {filesystem_uuid} && {unchanged} && '
              'test "$(cat /sys/class/block/md0/md/array_state)" = readonly && '
              'test "$(cat /sys/class/block/md0/md/sync_action)" = idle && '
              'grep -qx revival-fixture /srv/revival/data/file && '
              'umount /srv/revival/data && mdadm --stop /dev/md0 && sha256sum -c /tmp/members.before')
        print(f"RAID import: readonly /sys with {super_mode} superblock, exact flags retained on all paths PASS")


def test_nut_qcontrol(guest):
    shell(guest, "mkdir -p /tmp/nut-fixture && chown nut:nut /tmp/nut-fixture && chmod 750 /tmp/nut-fixture")
    put_text(guest, "/tmp/nut-fixture/ups.dev", "ups.status: OL\nups.model: Revival simulated UPS\n")
    put_text(guest, "/tmp/nut-fixture/ups.conf", "statepath = /tmp/nut-fixture\n[fixture]\n driver = dummy-ups\n port = /tmp/nut-fixture/ups.dev\n")
    put_text(guest, "/tmp/nut-fixture/upsd.conf", "LISTEN 127.0.0.1 3493\nSTATEPATH /tmp/nut-fixture\n")
    put_text(guest, "/tmp/nut-fixture/upsd.users", "# Read-only fixture with no management accounts.\n")
    shell(guest, "chgrp nut /tmp/nut-fixture/* && chmod 640 /tmp/nut-fixture/*")
    shell(guest, "export NUT_CONFPATH=/tmp/nut-fixture NUT_STATEPATH=/tmp/nut-fixture NUT_ALTPIDPATH=/tmp/nut-fixture; "
          "upsdrvctl start && upsd && sleep 2 && upsc fixture@127.0.0.1 | grep -E '^ups.status: OL'")
    print("NUT dummy-ups telemetry on loopback PASS")
    shell(guest, "upsd -c stop && upsdrvctl stop")

    put_text(guest, "/tmp/mock-qcontrol.lua", 'register("system-status")\n'
             'function system_status(s)\n'
             '  local state = assert(io.open("/tmp/qcontrol.state", "w"))\n'
             '  state:write(s, "\\n")\n'
             '  state:close()\n'
             'end\n')
    shell(guest, "qcontrol -f -c /tmp/mock-qcontrol.lua & qcontrol_pid=$!; sleep 1; qcontrol system-status start && "
          "sleep 1 && grep -qx start /tmp/qcontrol.state && "
          "test \"$(ls -ld /run/qcontrol/control.sock | cut -c1-10)\" = srwx------ && kill \"$qcontrol_pid\"")
    print("Qcontrol private socket and mock Lua, no actuators PASS")


def test_dropbear(guest, work, port):
    client = work / "key"
    subprocess.run(["ssh-keygen", "-qt", "ed25519", "-N", "", "-C", "revival-services", "-f", str(client)], check=True)
    shell(guest, "umask 077; mkdir -p /root/.ssh /run/dropbear")
    put_text(guest, "/root/.ssh/authorized_keys", client.with_suffix(".pub").read_text())
    host = shell(guest, "dropbearkey -t ed25519 -f /run/dropbear/host_ed25519 && dropbear -r /run/dropbear/host_ed25519 -p 22")
    host_key = next(line for line in host.splitlines() if line.startswith("ssh-ed25519 "))
    known = work / "known_hosts"
    known.write_text(f"[127.0.0.1]:{port} {host_key}\n")
    options = [
        "-F", "/dev/null", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
        "-o", f"UserKnownHostsFile={known}", "-o", "IdentitiesOnly=yes",
        "-o", "ConnectTimeout=20", "-o", "IdentityAgent=none", "-i", str(client),
    ]
    negative = subprocess.run(
        ["ssh", "-p", str(port), *options, "-o", "PubkeyAuthentication=no", "root@127.0.0.1", "true"],
        text=True, capture_output=True, timeout=35,
    )
    assert negative.returncode == 255 and "Permission denied (publickey)" in negative.stderr
    original = work / "sftp.input"
    original.write_bytes(b"Revival SFTP fixture\n")
    retrieved = work / "sftp.output"
    subprocess.run(["sftp", "-P", str(port), *options, "-b", "-", "root@127.0.0.1"],
                   text=True, input=f"put {original} /tmp/sftp.input\nget /tmp/sftp.input {retrieved}\n",
                   check=True, timeout=35)
    assert original.read_bytes() == retrieved.read_bytes()
    print("Dropbear Ed25519 and SFTP round trip, no-key denied PASS")


def test(args, log):
    with tempfile.TemporaryDirectory(prefix="revival-sv-") as tmp:
        work = Path(tmp)
        smb_port = port_on_loopback()
        ssh_port = port_on_loopback()
        if smb_port == ssh_port:
            raise RuntimeError("temporary test ports collided")
        images = args.images.resolve()
        capture = work / "smb.pcap"
        disks = []
        if args.debian_root:
            disks.append(args.debian_root.resolve())
        else:
            for name in ("md-a.img", "md-b.img"):
                path = work / name
                with path.open("wb") as disk:
                    size = (64 if args.raid_import else 32) * 1024 * 1024
                    disk.truncate(size)
                    if args.raid_import:
                        disk.seek(446)
                        disk.write(struct.pack("<B3xB3xII", 0, 0xfd, 2048, size // 512 - 2048))
                        disk.seek(510)
                        disk.write(b"\x55\xaa")
                disks.append(path)
        forwarding = f"hostfwd=tcp:127.0.0.1:{smb_port}-:445"
        if not args.debian_root:
            forwarding += f",hostfwd=tcp:127.0.0.1:{ssh_port}-:22"
        command = [
            "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
            "-kernel", str(images / "zImage"), "-dtb", str(images / "versatile-pb.dtb"),
            "-drive", f"file={images / 'rootfs.ext4'},if=scsi,format=raw",
            "-append", "rootwait root=/dev/sda console=ttyAMA0,115200",
            "-netdev", f"user,id=lab,restrict=on,{forwarding}",
            "-device", "rtl8139,netdev=lab,romfile=", "-snapshot", "-audio", "none",
            "-object", f"filter-dump,id=smbdump,netdev=lab,file={capture}",
        ]
        if args.raid_import:
            command += ["-device", "lsi53c895a,id=fixture"]
            for index, path in enumerate(disks):
                command += ["-drive", f"id=md{index},file={path},format=raw,if=none", "-device",
                            f"scsi-hd,bus=fixture.0,drive=md{index},serial=REVIVAL-MEMBER-{index}"]
        else:
            for path in disks:
                command += ["-drive", f"file={path},if=scsi,format=raw"]
        guest = pexpect.spawn(args.qemu, command, encoding="utf-8", codec_errors="replace", timeout=120)
        guest.logfile_read = log
        try:
            guest.expect("revival-(lab|services) login:")
            guest.sendline("root")
            guest.expect(r"# $", timeout=15)
            shell(guest, "uname -r; uname -m; grep -E '^(MemTotal|MemAvailable):' /proc/meminfo")
            if args.debian_root:
                prefix = "/tmp/armel"
                shell(guest, f"mkdir {prefix} && mount /dev/sdb {prefix}")
                shell(guest, f"mkdir -p {prefix}/dev {prefix}/proc {prefix}/tmp {prefix}/run")
                shell(guest, f"mount --bind /dev {prefix}/dev && mount -t proc proc {prefix}/proc")
                auth = configure_samba(guest, prefix, f"chroot {prefix}", work)
                test_samba(guest, smb_port, args.smbclient, auth, prefix)
                shell(guest, "kill $(pidof smbd) && sleep 2; umount /tmp/armel/proc && umount /tmp/armel/dev && umount /tmp/armel")
                print("Debian armel package fixture only. Buildroot-integrated services require their own test.")
            elif args.owner_smb:
                test_owner_samba(guest, smb_port, args.smbclient, work)
            elif args.storage_only:
                test_storage_and_nfs(guest)
            elif args.raid_import:
                test_raid_import(guest)
            else:
                shell(guest, "! pidof smbd nmbd rpcbind rpc.nfsd upsd dropbear qcontrol")
                auth = configure_samba(guest, "", "", work)
                test_samba(guest, smb_port, args.smbclient, auth)
                test_storage_and_nfs(guest)
                test_nut_qcontrol(guest)
                test_dropbear(guest, work, ssh_port)
                shell(guest, "grep -E '^(MemTotal|MemAvailable):' /proc/meminfo; grep '^cpu ' /proc/stat")
            guest.sendline("poweroff")
            guest.expect([r"reboot: [^\r\n]*?(System halted|Power down)", pexpect.EOF], timeout=35)
        finally:
            guest.close(force=True)
        if not args.storage_only and not args.raid_import:
            verify_encryption(capture)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("--qemu", default=os.environ.get("QEMU_SYSTEM_ARM", "qemu-system-arm"))
    parser.add_argument("--smbclient", default="smbclient")
    parser.add_argument("--console", required=True, type=Path)
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--debian-root", type=Path, help="ext4 image of staged Debian armel packages")
    scope.add_argument("--storage-only", action="store_true", help="run only the disposable RAID, ext4 and NFS fixtures")
    scope.add_argument("--raid-import", action="store_true", help="exercise the guarded read-only import with two virtual disks")
    scope.add_argument("--owner-smb", action="store_true", help="test the production-oriented single-owner read-only config against virtual media")
    args = parser.parse_args()
    with args.console.open("w") as handle:
        test(args, handle)
