#!/usr/bin/env python3
"""Exercise the SMB/NFS read-write profiles on a disposable ARM RAID1."""

import argparse
import json
import os
from pathlib import Path
import runpy
import secrets
import shlex
import shutil
import subprocess
import tempfile

import pexpect


HERE = Path(__file__).resolve().parent
release = runpy.run_path(str(HERE / "test-release-qemu.py"))
fixtures = runpy.run_path(str(HERE.parent / "phase5/test-services-qemu.py"))
shell = fixtures["shell"]
NFS_MOUNT = ("timeout 8 /sbin/mount.nfs 10.0.2.15:/srv/revival/data /run/client "
             "-o vers=3,proto=tcp,mountproto=tcp,nolock,rw,soft,timeo=5,retrans=1")

# This isolates the service wrappers from the separate RAID transition tests.
# It supplies the status contract on an actual virtual mount and synthetic devices.
STATUS_FIXTURE = """#!/bin/sh
set -eu
[ -f /run/fixture-rw-approved ]
md=/sys/class/block/md0
[ "$(cat "$md/md/degraded")" = 0 ]
case "$1:$(cat "$md/md/sync_action")" in
    status:idle|cached-status:idle|live-status:idle) ;;
    live-status:check) [ "$(cat "$md/md/mismatch_cnt")" = 0 ] ;;
    *) exit 1 ;;
esac
awk -v device="$(cat "$md/dev")" '
    $5=="/srv/revival/data" {
        seen++
        if ($3==device && $4=="/" && $6 ~ /^rw(,|$)/)
            for (i=7; i<=NF; i++) if ($i=="-" && $(i+1)=="ext4") good=1
    }
    END {exit !(seen==1 && good)}
' /proc/self/mountinfo
"""


def overlay(root, work, access=None, accounts=None):
    status_fixture = work / "raid-status-fixture"
    status_fixture.write_text(STATUS_FIXTURE, encoding="ascii")
    additions = {
        "/usr/sbin/revival-smb-read-only": HERE / "revival-smb-read-only",
        "/usr/sbin/revival-nfs-read-only": HERE / "revival-nfs-read-only",
        "/usr/sbin/revival-raid-read-write": status_fixture,
        "/etc/init.d/S53revival-nfs": HERE / "S53revival-nfs",
        "/usr/libexec/revival/config/adapters/samba": HERE / "config/adapters/samba",
        "/usr/libexec/revival/config/adapters/nfs": HERE / "config/adapters/nfs",
    }
    if access:
        additions["/usr/sbin/revival-access"] = access
    if accounts:
        additions["/usr/sbin/revival-accounts"] = accounts
    commands = []
    for target, source in additions.items():
        inode = subprocess.run(["debugfs", "-R", f"stat {target}", root], check=True, text=True, capture_output=True)
        if inode.stdout.startswith("Inode:"):
            commands.append(f"rm {target}")
        commands.extend((f"write {source} {target}", f"sif {target} mode 0100755"))
    for name in ("smb", "nfs"):
        target = f"/usr/sbin/revival-{name}-read-write"
        inode = subprocess.run(["debugfs", "-R", f"stat {target}", root], check=True, text=True, capture_output=True)
        if inode.stdout.startswith("Inode:"):
            if f'Fast link dest: "revival-{name}-read-only"' not in inode.stdout:
                raise ValueError(f"unexpected preinstalled service alias: {target}")
        else:
            commands.append(f"symlink {target} revival-{name}-read-only")
    batch = work / "debugfs"
    batch.write_text("\n".join(commands) + "\n", encoding="utf-8")
    updated = subprocess.run(["debugfs", "-w", "-f", batch, root], check=True, text=True, capture_output=True)
    if len(updated.stderr.splitlines()) != 1:
        raise RuntimeError(updated.stderr)


def check_samba(guest, work, args, port, password):
    auth = work / "auth"
    auth.touch(mode=0o600)
    auth.write_text(f"username=revival\npassword={password}\n", encoding="ascii")
    sample, retrieved = work / "sample", work / "retrieved"
    sample.write_text("authenticated fixture payload\n", encoding="ascii")
    client = [str(args.smbclient), "-s", "/dev/null", "//127.0.0.1/data", "-p", str(port),
              "--client-protection=encrypt"]
    subprocess.run(client + ["-A", str(auth), "-c", f"put {sample} probe/smb; get probe/smb {retrieved}"],
                   check=True, capture_output=True, timeout=30)
    assert retrieved.read_bytes() == sample.read_bytes()
    refused = subprocess.run(client + ["-N", "-U", "%", "-c", "ls"], capture_output=True, timeout=30)
    assert refused.returncode != 0, "guest access unexpectedly worked"
    shell(guest, "ls -ln /srv/revival/data/probe/smb | awk '$3==1000 && $4==1000 {ok=1} END {exit !ok}'")
    return client + ["-A", str(auth)], sample


def management(guest, action, request=None, *, blocked=False):
    command = action
    secret = None
    if request is not None:
        secret = request.get("password")
        command = f"printf '%s' {shlex.quote(json.dumps(request))} | {action}"
    reply = shell(guest, f"{command} >/run/reply; result=$?; cat /run/reply; "
                  f'test "$result" = {4 if blocked else 0}', password=secret)
    result = json.loads(next(line for line in reply.splitlines() if line.startswith("{")))
    if blocked:
        assert result == {"error": "samba_restart_unavailable"}, result
    return result


def setup_samba_changes(guest):
    accounts = management(guest, "revivalctl accounts get")
    password = secrets.token_hex(18)
    accounts = management(guest, "revivalctl accounts account-create",
                          {"name": "alice", "revision": accounts["revision"]})
    accounts = management(guest, "revivalctl accounts account-password",
                          {"name": "alice", "revision": accounts["revision"], "password": password})
    access = management(guest, "revivalctl access get")
    management(guest, "revivalctl access create",
               {"name": "alice", "revision": access["revision"], "permission": "read",
                "password": password, "identity": "linux"})
    group = {"name": "readers", "revision": accounts["revision"]}
    accounts = management(guest, "revivalctl accounts group-create", group)
    policy = management(guest, "revivalctl access shares-get")
    rule = next(group for group in policy["groups"] if group["name"] == "readers")
    share = {"name": "Work", "directory": "probe", "groups": [{**rule, "permission": "read"}]}
    saved = management(guest, "revivalctl access shares-set", {"revision": policy["revision"], "shares": [share]})
    assert saved["shares"] == [share]
    shell(guest, "revival-smb-read-write status && cd /run/revival-smb && "
          "sha256sum managed.pid recovery-intent smb-read-only.conf /var/lib/revival-state/samba/shares.json "
          "/var/lib/revival-state/samba/access-users.json >/run/live-before && cd /")
    return saved, accounts


def blocked_samba_changes(guest, policy, accounts):
    cleanup = {"revision": policy["revision"], "shares": []}
    for action in ("revivalctl access shares-set", "revival-access shares-apply"):
        management(guest, action, cleanup, blocked=True)
    management(guest, "revivalctl accounts group-remove",
               {"name": "readers", "revision": accounts["revision"]}, blocked=True)
    access = management(guest, "revivalctl access get")
    management(guest, "revivalctl access create",
               {"name": "reader", "revision": access["revision"], "permission": "read",
                "password": secrets.token_hex(18)}, blocked=True)
    management(guest, "revivalctl access revoke", {"name": "alice", "revision": access["revision"]}, blocked=True)
    management(guest, "revivalctl accounts account-password",
               {"name": "alice", "revision": accounts["revision"], "password": secrets.token_hex(18)}, blocked=True)
    assert management(guest, "revivalctl access get")["revision"] == access["revision"]
    assert management(guest, "revivalctl accounts get")["revision"] == accounts["revision"]
    assert management(guest, "revivalctl access shares-get")["revision"] == policy["revision"]
    shell(guest, r"""(
        set -eu
        adapter=/usr/libexec/revival/config/adapters/samba
        native=$("$adapter" read | awk '$1=="@native" {print $2}')
        test -n "$native"
        if printf 'share_name\tdata\nshare_directory\t.\ncipher_preference\tgcm\ncesa\tfalse\nencryption_policy\tif_required\nsigning_policy\tdefault\n' |
            REVIVAL_CONFIG_EXPECTED_NATIVE="$native" "$adapter" apply 2>/run/adapter-error; then exit 1; fi
        grep -q 'expected the owned writable RAID mount' /run/adapter-error
        test ! -e /var/lib/revival-state/samba/settings
        cd /run/revival-smb
        sha256sum -c /run/live-before
        revival-smb-read-write status
        grep -Fx check /sys/class/block/md0/md/sync_action
    )""")


def check_during_raid_check(guest, work, smb_client, sample, accounts):
    if accounts:
        saved, native = setup_samba_changes(guest)
    # Keep a real MD check in progress until both protocols have transferred data.
    # The disposable array has no foreground traffic when the bound is installed.
    second_mount = NFS_MOUNT.replace("/run/client ", "/run/new-client ")
    prompt = r"smb: [^>]+> "
    with pexpect.spawn(smb_client[0], smb_client[1:], encoding="utf-8", timeout=10) as established:
        established.expect(prompt)
        shell(guest, "cd /sys/class/block/md0/md && test \"$(cat sync_max)\" = max && "
              "grep -F '(system)' sync_speed_min sync_speed_max && "
              "echo 128 >sync_speed_min && echo 512 >sync_speed_max && "
              "grep -Fx '128 (local)' sync_speed_min && grep -Fx '512 (local)' sync_speed_max && "
              "cd / && "
              "echo 2048 >/sys/class/block/md0/md/sync_max && "
              "echo check >/sys/class/block/md0/md/sync_action && "
              "grep -Fx check /sys/class/block/md0/md/sync_action && "
              "revival-smb-read-write status && revival-nfs-read-write status && "
              "! revival-smb-read-write restart")
        if accounts:
            blocked_samba_changes(guest, saved, native)
        retrieved = work / "established-smb"
        established.sendline(f"get probe/smb {retrieved}")
        established.expect(prompt)
        assert retrieved.read_bytes() == sample.read_bytes()
        established.sendline(f"put {sample} probe/established-smb")
        established.expect(prompt)
        retrieved_new = work / "new-smb"
        subprocess.run(smb_client + ["-c", f"get probe/established-smb {retrieved_new}"],
                       check=True, capture_output=True, timeout=30)
        assert retrieved_new.read_bytes() == sample.read_bytes()
        established.sendline("quit")
        established.expect(pexpect.EOF)
    shell(guest, f"cp /run/client/probe/smb /run/client/probe/established-nfs && "
          "mkdir /run/new-client && " + second_mount + " && "
          "cmp /run/new-client/probe/smb /run/new-client/probe/established-nfs && "
          "cp /run/new-client/probe/smb /run/new-client/probe/new-nfs && "
          "cmp /srv/revival/data/probe/new-nfs /srv/revival/data/probe/smb && "
          "grep -Fx check /sys/class/block/md0/md/sync_action && "
          "umount /run/new-client && umount /run/client && "
          "revival-nfs-read-write stop && revival-smb-read-write stop && "
          "! revival-nfs-read-write start && ! revival-smb-read-write start && "
          "cd /sys/class/block/md0/md && echo idle >sync_action && echo max >sync_max && "
          "echo system >sync_speed_max && echo system >sync_speed_min && "
          "grep -F '(system)' sync_speed_min sync_speed_max && cd / && "
          "revival-nfs-read-write start && revival-smb-read-write start")
    if accounts:
        restored = management(guest, "revivalctl access shares-set", {"revision": saved["revision"], "shares": []})
        assert restored["shares"] == []
        shell(guest, "revival-smb-read-write status && flock -n /run/revival-smb/lock true")
        print("PASS Samba changes deferred before disconnect, persistent policy and sessions intact, idle retry succeeded")
    print("PASS live SMB/NFS status and established/new data sessions during a healthy MD check, "
          "cold starts deferred until idle")


def check_nfs_autostart(guest):
    shell(guest, r"""(
        set -eu
        adapter=/usr/libexec/revival/config/adapters/nfs
        before=$(pidof rpc.mountd nfsd)
        test -n "$before"
        exportfs -s >/run/exports-before
        for enabled in true false; do
            native=$("$adapter" read | awk '$1=="@native" {print $2}')
            test -n "$native"
            printf 'read_client\t10.0.2.15\nwrite_client\t10.0.2.15\nautostart\t%s\n' "$enabled" |
                REVIVAL_CONFIG_EXPECTED_NATIVE="$native" "$adapter" apply
            test "$("$adapter" read | awk '$1=="autostart" {print $2}')" = "$enabled"
            test "$(pidof rpc.mountd nfsd)" = "$before"
            exportfs -s >/run/exports-after
            cmp /run/exports-before /run/exports-after
            cp /run/client/probe/nfs /run/client/probe/autostart-$enabled
            cmp /srv/revival/data/probe/nfs /srv/revival/data/probe/autostart-$enabled
        done
    )""")
    print("PASS NFS autostart changes preserve the live export, processes and mounted client")


def test_services(guest, console, work, args, port):
    def publications(mount, samba, active, writer="10.0.2.15"):
        command = "revival-access shares-view" if args.access else "revival-nfs-read-only inspect"
        result = json.loads(next(line for line in shell(guest, command).splitlines() if line.startswith("{")))
        if args.access:
            assert (result["mount"], result["samba"]) == (mount, samba), result
            result = result["nfs"]
        assert result == {"read_client": "10.0.2.15", "write_client": writer, "active": active}, result

    shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
          "ip link set lo up && ip link set eth0 up && ip addr add 10.0.2.15/24 dev eth0 && "
          "printf '%s\\n' 'eth0 10.0.2.15 dhcp' >/run/interface && /usr/sbin/revival-state start && "
          "! revival-smb-read-write start && ! revival-nfs-read-write start && ! pidof smbd rpcbind")
    shell(guest, "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 --assume-clean --run "
          "/dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && mount /dev/md0 /srv/revival/data && "
          "mkdir /srv/revival/data/probe && chown revival:revival /srv/revival/data/probe && "
          "chmod 0700 /srv/revival/data/probe && touch /run/fixture-rw-approved && "
          "! revival-smb-read-write start && ! revival-nfs-read-write start && ! pidof smbd rpcbind")

    if args.accounts:
        shell(guest, "revival-accounts --initial-web-admin")
    password = secrets.token_hex(20)
    guest.logfile_read = None
    try:
        guest.sendline("revival-smb-read-only provision && printf '\\nREVIVAL_RW_PROVISIONED\\n'")
        guest.expect_exact("New SMB password:")
        guest.sendline(password)
        guest.expect_exact("Retype new SMB password:")
        guest.sendline(password)
        guest.expect(r"\r*\nREVIVAL_RW_PROVISIONED\r*\n", timeout=15)
    finally:
        guest.logfile_read = console
    shell(guest, "revival-smb-read-only enable && revival-smb-read-write enable && "
          "(umask 077; printf '%s\\n' '10.0.2.15' >/var/lib/revival-state/nfs-client; "
          "printf '%s\\n' '10.0.2.15 10.0.2.16' >/var/lib/revival-state/nfs-write-client) && "
          "! revival-smb-read-only start && ! revival-nfs-read-only start && ! revival-nfs-read-write start && "
          "! pidof smbd rpcbind")
    publications("read-write", "stopped", "stopped", None)
    shell(guest, "printf '%s\\n' 10.0.2.15 >/var/lib/revival-state/nfs-write-client && "
          "rm /run/fixture-rw-approved && ! revival-smb-read-write start && ! revival-nfs-read-write start && "
          "touch /run/fixture-rw-approved && umount /srv/revival/data && "
          "mount --bind /run /srv/revival/data && ! revival-smb-read-write start && ! revival-nfs-read-write start && "
          "! pidof smbd rpcbind && umount /srv/revival/data && mount /dev/md0 /srv/revival/data")
    shell(guest, "/etc/init.d/S53revival-nfs start && ! pidof rpcbind && "
          "revival-smb-read-write start && revival-smb-read-write status && ! revival-smb-read-only status && "
          "revival-nfs-read-write start && revival-nfs-read-write status && ! revival-nfs-read-only status")
    publications("read-write", "read-write", "read-write")
    if args.access:
        cli = json.loads(next(line for line in shell(guest, "revival-access shares-get").splitlines()
                              if line.startswith("{")))
        assert "directories" in cli and "samba" not in cli and "nfs" not in cli, cli
    shell(guest, "exec 7>/run/revival-nfs-read-only/lock && flock -n 7")
    publications("read-write", "read-write", "unknown")
    shell(guest, "exec 7>&-")
    shell(guest, "! su -s /bin/sh revival -c '/usr/sbin/revival-nfs-read-only inspect' >/run/inspect 2>&1 && "
          "grep -q 'root required' /run/inspect && ! grep -q '10.0.2' /run/inspect")
    if args.access:
        shell(guest, "! su -s /bin/sh revival -c '/usr/sbin/revival-access shares-view' >/run/inspect 2>&1 && "
              "grep -q 'requires_root' /run/inspect && ! grep -q '10.0.2' /run/inspect")
    shell(guest, "printf '%s\\n' 10.0.2.16 >/var/lib/revival-state/nfs-write-client")
    publications("read-write", "read-write", "unknown", "10.0.2.16")
    shell(guest, "printf '%s\\n' 10.0.2.15 >/var/lib/revival-state/nfs-write-client")
    smb_client, sample = check_samba(guest, work, args, port, password)
    shell(guest, f"mkdir /run/client && {NFS_MOUNT} && printf '%s\\n' 'NFS root squash fixture' >/run/client/probe/nfs && "
          "grep -Fxq 'NFS root squash fixture' /srv/revival/data/probe/nfs && "
          "ls -ln /srv/revival/data/probe/nfs | awk '$3==1000 && $4==1000 {ok=1} END {exit !ok}'")
    check_nfs_autostart(guest)
    check_during_raid_check(guest, work, smb_client, sample, args.accounts)
    shell(guest, "/etc/init.d/S53revival-nfs stop && ! pidof rpcbind rpc.mountd && "
          "test -z \"$(exportfs -s)\"")
    publications("read-write", "read-write", "stopped")
    shell(guest, "printf '%s\\n' 10.0.2.16 >/var/lib/revival-state/nfs-write-client && revival-nfs-read-write start")
    refused = shell(guest, f"! {NFS_MOUNT} && ! grep -q ' /run/client ' /proc/mounts")
    assert "denied" in refused.lower() or "not permitted" in refused.lower(), refused
    shell(guest, "/etc/init.d/S53revival-nfs stop && /etc/init.d/S52revival-smb stop && ! pidof smbd && "
          "revival-smb-read-write disable && test -f /var/lib/revival-state/samba/enabled && "
          "test -s /var/lib/revival-state/samba/private/passdb.tdb && "
          "umount /srv/revival/data && mdadm --stop /dev/md0")
    publications("unmounted", "stopped", "stopped", "10.0.2.16")

    shell(guest, "mdadm --assemble --readonly --config=/dev/null /dev/md0 /dev/sdb /dev/sdc && "
          "mount -t ext4 -o ro,noload /dev/md0 /srv/revival/data && "
          "revival-smb-read-only start && revival-smb-read-only status && "
          "revival-nfs-read-only start && revival-nfs-read-only status")
    publications("read-only", "read-only", "read-only", "10.0.2.16")
    print("PASS NFS inspection distinguishes malformed, stopped, busy, divergent and verified exports, root only")
    refused = subprocess.run(smb_client + ["-c", f"put {sample} probe/forbidden"], capture_output=True, timeout=30)
    assert refused.returncode != 0 and b"ACCESS_DENIED" in refused.stdout + refused.stderr
    shell(guest, f"{NFS_MOUNT} && grep -Fxq 'NFS root squash fixture' /run/client/probe/nfs && "
          "if (printf x >/run/client/probe/forbidden) 2>/dev/null; then false; "
          "else test ! -e /run/client/probe/forbidden; fi && "
          "umount /run/client && /etc/init.d/S53revival-nfs stop && /etc/init.d/S52revival-smb stop && "
          "umount /srv/revival/data && mdadm --stop /dev/md0")
    print("PASS independent policies, wrong mount/peer rejected, encrypted SMB write, NFS write squashed, "
          "orderly stop and both default read-only profiles refused writes")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--access", type=Path, help="also verify the supplied ARM revival-access shares-view")
    parser.add_argument("--accounts", type=Path, help="with --access, exercise live Samba policy transactions")
    for name in ("root", "state", "kernel", "dtb", "qemu", "qemu-data", "smbclient", "console"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    if args.accounts and not args.access:
        parser.error("--accounts requires --access")
    with tempfile.TemporaryDirectory(prefix="revival-data-write-") as folder, args.console.open("w") as console:
        work = Path(folder)
        root, disk = work / "root.ext4", work / "system.raw"
        shutil.copyfile(args.root, root)
        overlay(root, work, args.access, args.accounts)
        release["make_disk"](root, args.state, disk)
        port = release["free_local_port"]()
        command = ["-L", str(args.qemu_data), "-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic",
                   "-no-reboot", "-audio", "none", "-kernel", str(args.kernel), "-dtb", str(args.dtb),
                   "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
                   "-drive", f"file={disk},if=scsi,format=raw", "-snapshot",
                   "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{port}-:445",
                   "-device", "rtl8139,netdev=lab,romfile="]
        for name in ("member-a", "member-b"):
            member = work / name
            with member.open("xb") as stream:
                stream.truncate(32 * 1024**2)
            command += ["-drive", f"file={member},if=scsi,format=raw"]
        guest = pexpect.spawn(str(args.qemu), command, encoding="utf-8", codec_errors="replace", timeout=45,
                              env=os.environ)
        guest.logfile_read = console
        try:
            guest.expect(r"# $")
            test_services(guest, console, work, args, port)
        finally:
            guest.close(force=True)
        release["check_root"](root, disk)


if __name__ == "__main__":
    main()
