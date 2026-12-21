#!/usr/bin/env python3
"""Exercise the ARM access policy, Samba and read-only passwd bind in a QEMU snapshot."""

import argparse
from hashlib import file_digest
import json
import os
from pathlib import Path
import runpy
import secrets
import shlex
import subprocess
import tempfile

import pexpect

REPO = Path(__file__).resolve().parents[3]
FIXTURE = runpy.run_path(str(REPO / "buildroot/phase5/test-services-qemu.py"))
shell, put_text = (FIXTURE[key] for key in ("shell", "put_text"))
LAN = "10.0.2.15"
DATA = "/srv/revival/data"
PASSDB = "/var/lib/revival-state/samba"
SMB = "/usr/sbin/revival-smb-read-only"


def digest(path):
    with path.open("rb") as source:
        return file_digest(source, "sha256").hexdigest()


def test(args, work):
    previous_digest = digest(args.disk)
    disk = args.disk
    if args.overlay:
        disk = runpy.run_path(str(Path(__file__).with_name("test-native-accounts-qemu.py")))["stage"](args, work)
    dtb = work / "seeded.dtb"
    tree = subprocess.check_output([args.dtc, "-q", "-I", "dtb", "-O", "dts", args.dtb], text=True)
    assert tree.count("\tchosen {") == 1 and "rng-seed" not in tree
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    subprocess.run([args.dtc, "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
                   input=tree, text=True, check=True)
    cli = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic", "-no-reboot",
           "-audio", "none", "-monitor", "none", "-snapshot", "-kernel", str(args.kernel),
           "-dtb", str(dtb), "-drive", f"file={disk},if=scsi,format=raw",
           "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
           "-netdev", "user,id=lab,restrict=on", "-device", "rtl8139,netdev=lab,romfile="]
    drives = ["member-a", "member-b"]
    if args.separate_test_volume:
        drives.append("private")
    persist = args.private_areas and not args.separate_test_volume
    if persist:
        if (not args.overlay or disk != work / "disk.raw" or disk.is_symlink() or
                disk.samefile(args.disk) or disk.stat().st_nlink != 1):
            raise ValueError("private cold boots need a disposable staged copy")
        cli.remove("-snapshot")
    for name in drives:
        member = work / name
        with member.open("xb") as stream:
            stream.truncate(32 * 1024**2)
        cli += ["-drive", f"file={member},if=scsi,format=raw"]

    with args.log.open("w") as log:
        guest = pexpect.spawn(str(args.qemu), cli, timeout=45, encoding="utf-8", codec_errors="replace")
        guest.logfile_read = log

        def secret_file(path, contents):
            original = guest.logfile_read
            guest.logfile_read = None
            try:
                put_text(guest, path, contents)
            finally:
                guest.logfile_read = original

        def state():
            value = shell(guest, "/usr/sbin/revival-access get")
            return json.loads(next(line for line in value.splitlines() if line.startswith("{")))

        def change(action, name, revision, *, permission=None, password=None, identity=None, code=0):
            body = {"revision": revision, "name": name}
            if permission is not None:
                body["permission"] = permission
            if password is not None:
                body["password"] = password
            if identity:
                body["identity"] = identity
            secret_file("/run/access-request", json.dumps(body))
            shell(guest, f"set +e; /usr/sbin/revival-access {action} </run/access-request >/run/access-reply; "
                  "result=$?; rm /run/access-request; "
                  f'test "$result" = {code} || {{ cat /run/access-reply; false; }}')
            reply = shell(guest, "cat /run/access-reply")
            assert password is None or password not in reply

        def smb(name, instruction, succeeds=True, share="data", protection="encrypt"):
            condition = "" if succeeds else "! "
            no_encryption = " --option='client smb encrypt=off'" if protection == "sign" else ""
            shell(guest, f"{condition}smbclient //{LAN}/{share} -A /run/{name}.auth -m SMB3 "
                  f"--client-protection={protection}{no_encryption} -c {shlex.quote(instruction)}")

        def cold_check(share, policy, save):
            nonlocal guest

            def poweroff():
                shell(guest, f"{SMB} stop && umount {DATA} && mdadm --stop /dev/md0 && "
                      "sync && umount /var/lib/revival-state")
                guest.sendline("reboot -f")
                guest.expect(pexpect.EOF, timeout=20)
                guest.close()
                assert guest.exitstatus == 0

            poweroff()
            for title, image, published in (
                ("restart", work / "root.ext4", True),
                ("legacy", args.root, False),
                ("restore", work / "root.ext4", True),
            ):
                # Exchange only p1 on the disposable disk with QEMU stopped.
                if title != "restart":
                    assert image.stat().st_size == args.root.stat().st_size
                    subprocess.run(["dd", f"if={image}", f"of={disk}", "bs=1M", "seek=1",
                                    "conv=notrunc", "status=none"], check=True)
                guest = pexpect.spawn(str(args.qemu), cli, timeout=45, encoding="utf-8", codec_errors="replace")
                guest.logfile_read = log
                guest.expect(r"# $")
                shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
                      "ip link set lo up && ip link set eth0 up && "
                      f"ip addr add {LAN}/24 dev eth0 && printf 'eth0 {LAN} static\\n' >/run/interface && "
                      "/usr/sbin/revival-state start && /etc/init.d/S36revival-accounts start && "
                      "mdadm --assemble --readonly --run /dev/md0 /dev/sdb /dev/sdc && "
                      f"mount -t ext4 -o ro,noload /dev/md0 {DATA} && {SMB} start")
                for user in ("revival", "hugo", "gloria"):
                    authorization(user, saved[user])
                smb("revival", "get probe /run/control")
                shell(guest, f"cmp {DATA}/probe /run/control")
                if title == "legacy":
                    assert "private_areas" not in policy()
                    smb("gloria", "ls", succeeds=False, share=share)
                    assert save([], primary_encryption="if_required")["legacy"]["encryption"] == "if_required"
                    assert save([], primary_encryption="required")["legacy"]["encryption"] == "required"
                    shell(guest, f"test ! -e {PASSDB}/shares.json")
                    editors = next(g for g in policy()["groups"] if g["name"] == "editors")
                    ordinary = [{"name": share, "directory": "Legacy",
                                 "groups": [{**editors, "permission": "read"}]}]
                    assert save(ordinary)["shares"] == ordinary
                    smb("gloria", "ls", share=share)
                if title == "restore":
                    area = policy()["private_areas"][0]
                    assert area["conflict"] and not area["available"] and not area["members"]
                    smb("gloria", "ls", share=share)
                    smb("gloria", "get private-file /run/collision", succeeds=False, share=share)
                    shell(guest, "test ! -e /run/collision")
                    assert not save([])["shares"]
                    assert policy()["private_areas"][0]["available"]
                    print("PASS legacy shares rewritten, removed and recreated with collision; ordinary service preserved")
                smb("hugo", "ls", succeeds=False, share=share)
                smb("gloria", "get private-file /run/private", succeeds=published, share=share)
                if published:
                    shell(guest, "cmp /run/control /run/private")
                else:
                    shell(guest, "test ! -e /run/private")
                poweroff()
                print(f"PASS cold {title}, legacy share, private availability {published}, revoked user excluded")

        saved = {}

        def authorization(name, password):
            if persist and name in ("gloria", "hugo", "revival"):
                saved[name] = password
            secret_file(f"/run/{name}.auth", f"username = {name}\npassword = {password}\n")

        def accounts(action="get", *, name=None, password=None, members=None, code=0):
            if action != "get":
                body = {"name": name, "revision": accounts()["revision"]}
                if password:
                    body["password"] = password
                if members is not None:
                    body["members"] = members
                secret_file("/run/native-request", json.dumps(body))
                shell(guest, f"/usr/sbin/revival-accounts {action} </run/native-request >/run/native-reply; "
                      f'result=$?; rm /run/native-request; test "$result" = {code} || {{ cat /run/native-reply; false; }}')
                result = shell(guest, "cat /run/native-reply")
            else:
                result = shell(guest, "/usr/sbin/revival-accounts get")
            return json.loads(next(line for line in result.splitlines() if line.startswith("{")))

        def linux_auth(name, password, succeeds=True):
            secret_file("/run/verify-native", password)
            # put_text appends a newline, while the internal verifier reads the exact password bytes.
            condition = "" if succeeds else "! "
            shell(guest, f"{condition}(printf '%s' \"$(cat /run/verify-native)\" | /usr/sbin/revival-accounts --verify-smb {name})")

        def linked_test(pw):
            keys = {name: secrets.token_urlsafe(18) for name in ("original", "rotated", "interrupted")}
            accounts("account-create", name="alice")
            accounts("account-password", name="alice", password=keys["original"])
            assert {"name": "alice", "uid": 3001} in state()["linux_candidates"]
            legacy = state()["users"]
            change("create", "alice", state()["revision"], permission="read", password=pw["new"],
                   identity="linux", code=3)
            assert state()["users"] == legacy
            change("create", "alice", state()["revision"], permission="read", password=keys["original"], identity="linux")
            row = next(user for user in state()["users"] if user["name"] == "alice")
            assert row == {"name": "alice", "uid": 3001, "gid": 65534, "linked": True,
                           "syncing": False, "permission": "read", "primary_permission": "read"}, row
            # A concurrent publication writer must not make a linked grant appear current.
            locked = shell(guest, "(exec 7</run/revival-accounts/publish.lock; flock -x -n 7 && "
                           "/usr/sbin/revival-access get)")
            snapshot = json.loads(next(line for line in locked.splitlines() if line.startswith("{")))
            pending = next(user for user in snapshot["users"] if user["name"] == "alice")
            assert pending == {**row, "primary_permission": "unavailable"}, pending
            assert next(user for user in state()["users"] if user["name"] == "alice") == row
            shell(guest, "test \"$(grep -c '^alice:' /etc/passwd)\" = 1 && id -u alice | grep -qx 3001")
            authorization("alice", keys["original"])
            smb("alice", "get probe /run/linked-proof")
            shell(guest, "cmp /run/payload /run/linked-proof")
            change("permission", "alice", state()["revision"], permission="write")
            smb("alice", "put /run/payload linked-raid-ro", succeeds=False)
            shell(guest, f"{SMB} stop && umount {DATA} && mdadm --readwrite /dev/md0 && "
                  f"mount -t ext4 /dev/md0 {DATA} && "
                  "sed 's/^    read only = yes$/    read only = no/' "
                  "/run/revival-smb/smb-read-only.conf >/run/smb-writable-fixture.conf && "
                  "/usr/sbin/smbd -D -s /run/smb-writable-fixture.conf "
                  f"--option=interfaces={LAN} && sleep 1")
            smb("alice", "put /run/payload linked-write")
            smb("writer", "put /run/payload legacy-denied", succeeds=False)
            shell(guest, f"cmp /run/payload {DATA}/linked-write && test ! -e {DATA}/legacy-denied && "
                  f"ls -ldn {DATA}/linked-write | awk -v uid=$(id -u revival) '$3==uid {{found=1}} END {{exit !found}}' && "
                  f"kill -TERM $(pidof smbd) && sleep 1 && ! pidof smbd && umount {DATA} && "
                  f"mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 {DATA} && {SMB} start")
            change("password", "alice", state()["revision"], password=keys["rotated"], code=3)
            assert accounts("account-lock", name="alice", code=3)["error"] == "samba_link_must_be_revoked"
            assert accounts("account-remove", name="alice", code=3)["error"] == "samba_link_must_be_revoked"
            changed = accounts("account-password", name="alice", password=keys["rotated"])
            assert changed["published"]
            shell(guest, "flock -n /var/lib/revival-state true")
            linux_auth("alice", keys["original"], succeeds=False)
            linux_auth("alice", keys["rotated"])
            smb("alice", "ls", succeeds=False)
            authorization("alice", keys["rotated"])
            smb("alice", "ls")
            print("PASS native user selection, UID continuity, encrypted share access, guarded permissions and common rotation")

            shell(guest, "cp /usr/sbin/revival-accounts /run/native-backend")
            put_text(guest, "/run/native-failure", "#!/bin/sh\n"
                     "if [ \"$1\" = --commit-smb-password ]; then : >/run/native-commit-refused; exit 4; fi\n"
                     "exec /run/native-backend \"$@\"\n")
            shell(guest, "chmod 0700 /run/native-failure && mount --bind /run/native-failure /usr/sbin/revival-accounts")
            assert accounts("account-password", name="alice", password=keys["interrupted"], code=4)["error"] == "linked_password_unconfirmed"
            shell(guest, "test -f /run/native-commit-refused")
            row = next(user for user in state()["users"] if user["name"] == "alice")
            assert row["permission"] == "write" and row["syncing"] and row["primary_permission"] == "unavailable"
            linux_auth("alice", keys["rotated"])
            smb("alice", "ls", succeeds=False)
            authorization("alice", keys["interrupted"])
            smb("alice", "ls", succeeds=False)
            smb("revival", "ls")
            smb("writer", "ls")
            shell(guest, "umount /usr/sbin/revival-accounts")
            assert accounts("account-password", name="alice", password=keys["interrupted"])["published"]
            assert not next(user for user in state()["users"] if user["name"] == "alice")["syncing"]
            smb("alice", "ls")
            linux_auth("alice", keys["interrupted"])
            change("revoke", "alice", state()["revision"])
            smb("alice", "ls", succeeds=False)
            linux_auth("alice", keys["interrupted"])
            accounts("account-remove", name="alice")
            assert state()["users"] == legacy
            shell(guest, f'rm /run/verify-native && grep -q "\\\"version\\\":1" {PASSDB}/access-users.json')
            print("PASS write interrupted after passdb, grant suspended, old SMB users available, retry and independent revoke")

        def group_share_test():
            album = "Album Città"
            album_dir = shlex.quote(f"{DATA}/Team/{album}")

            def file_request(actor, action, body, *, code=1, admin=False):
                request = shlex.quote(json.dumps(body))
                reply = shell(guest, f"printf '%s' {request} | /usr/libexec/revival/revival-files {action} "
                              f"{actor} $(id -u {actor}) {int(admin)} >/run/files-reply; "
                              f'result=$?; cat /run/files-reply; test "$result" = {code}')
                return json.loads(next(line for line in reply.splitlines() if line.startswith(("{", "["))))

            def policy():
                reply = shell(guest, "/usr/sbin/revival-access shares-get")
                return json.loads(next(line for line in reply.splitlines() if line.startswith("{")))

            def format_required(check_legacy_paths=False):
                check = " check-legacy-paths" if check_legacy_paths else ""
                reply = shell(guest, "(exec 7</var/lib/revival-state; flock -x 7 && "
                              f"/usr/sbin/revival-access --state-format-locked 7{check})")
                result = next(line for line in reply.splitlines() if line in ("1", "2", "legacy_paths_unavailable"))
                return int(result) if result.isdecimal() else result

            def save(shares, *, code=0, revision=None, primary_groups=..., primary_encryption=...):
                revision = revision or policy()["revision"]
                document = {"revision": revision, "shares": shares}
                if primary_groups is not ...:
                    document["primary_groups"] = primary_groups
                if primary_encryption is not ...:
                    document["primary_encryption"] = primary_encryption
                put_text(guest, "/run/group-shares.json", json.dumps(document))
                reply = shell(guest, "/usr/sbin/revival-access shares-set </run/group-shares.json "
                              f'>/run/group-shares.reply; result=$?; cat /run/group-shares.reply; '
                              f'test "$result" = {code}')
                return json.loads(next(line for line in reply.splitlines() if line.startswith("{")))

            def observed_protection(share, *, encrypted):
                # Samba's client can still activate encryption when the share requires it.
                # Check the protocol in use on the tree connection, not the client preference.
                guard = '$(NF-1) ~ /AES-/' if encrypted else '$(NF-1) == "-"'
                shell(guest, "mkfifo /run/smb-protection.fifo && exec 6<>/run/smb-protection.fifo && "
                      f"(smbclient //{LAN}/{share} -A /run/hugo.auth -m SMB3 --client-protection=sign "
                      "--option='client smb encrypt=off' <&6 >/run/smb-protection.log 2>&1 &)")
                shell(guest, "printf 'ls\\n' >&6; for attempt in 1 2 3 4 5; do "
                      "smbstatus -s /run/revival-smb/smb-read-only.conf -S 2>/dev/null > /run/tree-status; "
                      f"grep -q '^{share} ' /run/tree-status && break; sleep 1; done; "
                      "printf 'quit\\n' >&6; exec 6>&-; unlink /run/smb-protection.fifo; "
                      f"awk '$1 == \"{share}\" && {guard} && $NF ~ /AES-/ {{print; found=1}} "
                      "END {exit !found}' /run/tree-status")

            for name in ("gloria", "hugo"):
                password = secrets.token_urlsafe(18)
                accounts("account-create", name=name)
                accounts("account-password", name=name, password=password)
                change("create", name, state()["revision"], permission="groups" if args.private_groups_only else "read",
                       password=password, identity="linux")
                authorization(name, password)
            groups = [("editors", ["hugo"])] if args.private_groups_only else [
                ("readers", ["gloria"]), ("editors", ["hugo"])]
            for name, members in groups:
                accounts("group-create", name=name)
                accounts("group-members", name=name, members=members)
            def record_mount():
                shell(guest, "umask 077; : >/run/revival-raid-startup.lock; "
                      "sequence=$(cat /sys/class/block/md0/diskseq) && device=$(cat /sys/class/block/md0/dev) && "
                      "uuid=$(mdadm --detail --export /dev/md0 | sed -n 's/^MD_UUID=//p') && "
                      f'mount_id=$(awk \'$5=="{DATA}" {{print $1}}\' /proc/self/mountinfo) && '
                      "printf '%s %s %s %s\\n' \"$sequence\" \"$device\" \"$uuid\" \"$mount_id\" "
                      ">/run/revival-raid-startup.owner")

            if args.private_areas:
                from private_guest import exercise
                share = exercise(guest, shell, put_text, smb, accounts, policy, file_request, LAN, args.separate_test_volume, record_mount, args.private_groups_only)
                if args.private_groups_only:
                    for user in ("hugo", "gloria"):
                        smb(user, "ls", succeeds=False)
                        change("revoke", user, state()["revision"])
                        smb(user, "ls", succeeds=False, share=share)
                    assert not policy()["private_areas"][0]["members"]
                    print("PASS isolated lab identities, no ordinary share, revoke both SMB grants")
                    power = f"{SMB} stop && umount {DATA} && mdadm --stop /dev/md0"
                    shell(guest, power)
                elif persist:
                    cold_check(share, policy, save)
                assert digest(args.disk) == previous_digest
                return
            # Prepare the isolated test directories before returning to read-only mode.
            shell(guest, f"{SMB} stop && umount {DATA} && mdadm --readwrite /dev/md0 && "
                  f"mount -t ext4 /dev/md0 {DATA} && mkdir -p {DATA}/Legacy {album_dir} && "
                  f"cp /run/payload {DATA}/Legacy/probe && cp /run/payload {DATA}/Team/secret && "
                  f"cp /run/payload {album_dir}/photo && "
                  f"chown -R revival:revival {DATA}/Legacy {DATA}/Team && "
                  f"ln -s Team {DATA}/FakeTeam && umount {DATA} && mdadm --readonly /dev/md0 && "
                  f"mount -t ext4 -o ro,noload /dev/md0 {DATA} && {SMB} start")
            before = policy()
            assert format_required() == 1
            assert before["legacy"] == {"name": "data", "directory": ".", "encryption": "required"}
            assert before["shares"] == [] and {"Legacy", "Team"} <= set(before["directories"])
            assert "FakeTeam" not in before["directories"]
            if args.group_files:
                record_mount()
                assert file_request("gloria", "list", {}) == [{"name": "data", "permission": "read"}]
                volume = file_request("gloria", "list", {"share": "data", "path": "Team"})
                assert not volume["writable"] and {row["name"] for row in volume["entries"]} == {"secret", album}, volume
            rules = [{**group, "permission": "read" if group["name"] == "readers" else "write"}
                     for group in before["groups"] if group["name"] in ("readers", "editors")]
            assert len(rules) == 2
            shared = [{"name": "Work", "directory": "Team", "groups": rules}]
            assert save(shared)["shares"] == shared
            optional = [{**shared[0], "encryption": "if_required"}]
            assert save([{**shared[0], "encryption": "off"}], code=2)["error"] == "invalid_share_policy"
            assert save(shared, primary_encryption="off", code=2)["error"] == "invalid_share_policy"
            assert save(optional)["shares"] == optional
            assert format_required() == 1
            shell(guest, f"! grep -q encryption {PASSDB}/shares.json && {SMB} restart")
            assert policy()["shares"] == optional
            assert save(shared)["shares"] == optional
            smb("hugo", "get secret /run/smb-signed", share="Work", protection="sign")
            smb("hugo", "get secret /run/smb-encrypted", share="Work")
            observed_protection("data", encrypted=True)
            observed_protection("Work", encrypted=False)
            assert save([{**shared[0], "encryption": "required"}], primary_encryption="if_required")["shares"] == shared
            assert policy()["legacy"]["encryption"] == "if_required"
            smb("hugo", "get Team/secret /run/smb-main-signed", protection="sign")
            observed_protection("data", encrypted=False)
            observed_protection("Work", encrypted=True)
            shell(guest, "cmp /run/smb-signed /run/smb-encrypted && cmp /run/smb-signed /run/smb-main-signed")
            assert save(shared, primary_encryption="required")["legacy"]["encryption"] == "required"
            print("PASS required and optional SMB3 encryption on separate shares, signing, matching payloads and legacy state")
            change("permission", "gloria", state()["revision"], permission="groups")
            def check_primary(gloria, hugo):
                current = state()
                rows = {row["name"]: row for row in current["users"]}
                for name, saved, mode in (("gloria", "groups", gloria), ("hugo", "read", hugo)):
                    expected = "read" if mode == "write" and not current["writable"] else mode
                    assert rows[name]["permission"] == saved and rows[name]["primary_permission"] == expected, rows[name]

            check_primary("none", "read")
            smb("gloria", "ls", succeeds=False)
            smb("gloria", "get secret /run/group-only", share="Work")
            smb("hugo", "get Team/secret /run/full-access")
            if args.group_files:
                assert file_request("gloria", "list", {}) == [{"name": "Work", "permission": "read"}]
                assert file_request("gloria", "list", {"share": "data", "path": "Team"}, code=6)["error"] == "forbidden"
                assert file_request("hugo", "list", {}) == [{"name": "data", "permission": "read"},
                                                             {"name": "Work", "permission": "write"}]
            primary_rules = [{**next(rule for rule in rules if rule["name"] == "readers"), "permission": "write"}]
            nested = {"name": "Album", "directory": f"Team/{album}", "groups": [rules[1]]}
            assert policy()["primary_groups"] is None
            assert save(shared, primary_groups=[])["primary_groups"] == []
            check_primary("none", "none")
            smb("hugo", "ls", succeeds=False)
            assert save([*shared, nested], primary_groups=primary_rules)["primary_groups"] == primary_rules
            check_primary("write", "none")
            assert format_required() == 2
            shell(guest, "mkdir -p -m 0700 /var/lib/revival-state/system-update && "
                  "touch /var/lib/revival-state/system-update/request")
            assert save(shared, primary_groups=None, code=3)["error"] == "system_update_in_progress"
            shell(guest, "unlink /var/lib/revival-state/system-update/request")
            smb("gloria", "get Team/secret /run/group-data")
            smb("hugo", "ls", succeeds=False)
            smb("hugo", "get photo /run/nested-photo", share="Album")
            smb("gloria", "ls", succeeds=False, share="Album")
            if args.group_files:
                assert file_request("gloria", "list", {}) == [{"name": "data", "permission": "write"},
                                                              {"name": "Work", "permission": "read"}]
                page = file_request("hugo", "list", {"share": "Album"})
                assert [row["name"] for row in page["entries"]] == ["photo"], page
            assert save([*shared, {**nested, "directory": f"FakeTeam/{album}"}], code=3)["error"] == "samba_share_directories_unavailable"
            assert save(shared, primary_groups=None)["primary_groups"] is None
            check_primary("none", "read")
            assert format_required() == 1
            print("PASS authority of groups on data, per-account grants replaced, nested SMB and Files scope, symlink rejected")
            change("permission", "gloria", state()["revision"], permission="read")
            print("PASS independent group access while data still publishes the entire volume")
            shell(guest, f"{SMB} stop && "
                  f"printf 'share_name\\tdata\\nshare_directory\\tLegacy\\ncipher_preference\\tccm\\n' >{PASSDB}/settings && "
                  f"chmod 0600 {PASSDB}/settings && {SMB} start")
            assert save(shared, code=3, revision=before["revision"])["error"] == "samba_shares_revision_conflict"
            assert save([{**shared[0], "directory": "fake"}], code=3)["error"] == "samba_share_directories_unavailable"
            assert save([{**shared[0], "directory": "FakeTeam"}], code=3)["error"] == "samba_share_directories_unavailable"
            saved = save(shared)
            assert saved["shares"] == shared and not saved["writable"]
            shell(guest, f"mkdir /run/group-rollback && cp {SMB} /run/group-rollback/revival-smb-read-only")
            put_text(guest, "/run/group-rollback/once", "#!/bin/sh\n"
                     'if [ "$1" = config-preflight ] && [ -f /run/group-rollback/fail-start ]; then\n'
                     "    flock -n /run/revival-smb/lock true && exit 97\n"
                     "    : >/run/group-rollback/lifecycle-held\nfi\n"
                     'if [ "$1" = start ] && [ -f /run/group-rollback/fail-start ]; then\n'
                     "    unlink /run/group-rollback/fail-start\n    exit 1\nfi\n"
                     'exec /run/group-rollback/revival-smb-read-only "$@"\n')
            shell(guest, "chmod 0700 /run/group-rollback/once && : >/run/group-rollback/fail-start && "
                  f"mount --bind /run/group-rollback/once {SMB}")
            assert save([{**shared[0], "name": "Temporary"}], code=4)["error"] == "samba_share_change_reverted"
            shell(guest, f"test ! -e /run/group-rollback/fail-start && "
                  f"test -f /run/group-rollback/lifecycle-held && umount {SMB}")
            assert policy()["revision"] == saved["revision"] and policy()["shares"] == shared
            smb("hugo", "ls", share="Work")
            smb("hugo", "ls", succeeds=False, share="Temporary")
            shell(guest, "/usr/sbin/revival-access --shares-validate data . && "
                  "! /usr/sbin/revival-access --shares-validate Work Legacy")
            smb("writer", "get probe /run/legacy-still-works")
            smb("writer", "ls", succeeds=False, share="Work")
            smb("gloria", "get ../Team/secret /run/group-bypass", succeeds=False)
            smb("gloria", "get secret /run/read-work", share="Work")
            smb("hugo", "put /run/payload global-ro-denied", succeeds=False, share="Work")
            shell(guest, f"cmp /run/payload /run/read-work && test ! -e /run/group-bypass && "
                  f"test ! -e {DATA}/Team/global-ro-denied")

            for name, permission in (("gloria", "read"), ("hugo", "write")):
                reply = shell(guest, f"/usr/sbin/revival-access --file-roots {name} $(id -u {name}) 0")
                roots = json.loads(next(line for line in reply.splitlines() if line.startswith("{")))["roots"]
                assert roots == [{"name": "data", "directory": "Legacy", "permission": "read"},
                                 {"name": "Work", "directory": "Team", "permission": permission}]
            if args.group_files:
                listing = file_request("gloria", "list", {"share": "Work"})
                assert any(item["name"] == "secret" and not item["can_delete"] for item in listing["entries"])
                assert file_request("hugo", "delete", {"share": "Work", "path": "", "name": "secret"},
                                    code=6)["error"] == "read_only"
                shell(guest, f"test -f {DATA}/Team/secret")

            assert save([*shared, nested])["shares"] == [*shared, nested]
            shell(guest, f"{SMB} stop && umount {DATA} && mdadm --readwrite /dev/md0 && "
                  f"mount -t ext4 /dev/md0 {DATA} && mv {album_dir} {DATA}/Team/Archive && "
                  "cp /run/smb-owner.conf /run/group-writable.conf && "
                  "chmod 0600 /run/group-writable.conf && "
                  "sed -i 's|^    path = /srv/revival/data$|    path = /srv/revival/data/Legacy|' /run/group-writable.conf && "
                  "/usr/sbin/revival-access --render /run/group-writable.conf no && "
                  f"/usr/sbin/smbd -D -s /run/group-writable.conf --option=interfaces={LAN} && sleep 1")
            smb("gloria", "put /run/payload group-denied", succeeds=False, share="Work")
            smb("hugo", "put /run/payload group-written", share="Work")
            smb("hugo", "ls", succeeds=False, share="Album")
            smb("writer", "ls")
            shell(guest, f"cmp /run/payload {DATA}/Team/group-written && test ! -e {DATA}/Team/group-denied && "
                  "kill -TERM $(pidof smbd) && sleep 1 && ! pidof smbd && "
                  f"mv {DATA}/Team/Archive {album_dir} && umount {DATA} && "
                  f"mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 {DATA} && {SMB} start")
            assert save(shared)["shares"] == shared
            shell(guest, f"{SMB} stop && umount {DATA} && mdadm --readwrite /dev/md0 && "
                  f"mount -t ext4 /dev/md0 {DATA} && mv {DATA}/Team {DATA}/RenamedTeam")
            assert format_required() == 1
            assert format_required(check_legacy_paths=True) == "legacy_paths_unavailable"
            shell(guest, f"mv {DATA}/RenamedTeam {DATA}/Team && umount {DATA} && "
                  f"mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 {DATA} && {SMB} start")
            assert format_required(check_legacy_paths=True) == 1
            print("PASS missing folder excludes only its share and prevents reboot into a legacy root")

            shell(guest, "mkfifo /run/group-reader.fifo && exec 6<>/run/group-reader.fifo")
            shell(guest, f"smbclient //{LAN}/Work -A /run/gloria.auth -m SMB3 --client-protection=encrypt "
                  "<&6 >/run/group-open-session.log 2>&1 & :")
            shell(guest, "printf 'ls\\n' >&6 && for trial in 1 2 3 4 5; do "
                  "smbstatus -s /run/revival-smb/smb-read-only.conf -b 2>/dev/null | grep -wq gloria && break; "
                  "sleep 1; done; smbstatus -s /run/revival-smb/smb-read-only.conf -b | grep -w gloria")
            accounts("group-members", name="readers", members=[])
            shell(guest, "printf 'get secret /run/forbidden-after-group-revoke\\nquit\\n' >&6 && "
                  "sleep 1 && test ! -e /run/forbidden-after-group-revoke && exec 6>&-")
            smb("gloria", "ls", succeeds=False, share="Work")
            if args.group_files:
                assert file_request("gloria", "list", {"share": "Work"}, code=6)["error"] == "forbidden"
            smb("gloria", "ls")
            smb("hugo", "ls", share="Work")
            primary_editor = [next(rule for rule in rules if rule["name"] == "editors")]
            assert save(shared, primary_groups=primary_editor)["primary_groups"] == primary_editor
            accounts("group-remove", name="editors")
            smb("hugo", "ls", succeeds=False, share="Work")
            smb("hugo", "ls", succeeds=False)
            assert save([{**shared[0], "name": "NewWork"}], code=3)["error"] == "samba_share_groups_changed"
            assert save([])["primary_groups"] == primary_editor
            assert save([], primary_groups=None)["shares"] == []
            shell(guest, f"test ! -e {PASSDB}/shares.json")
            smb("hugo", "ls")
            print("PASS group folders, live revoke, separate removal of obsolete grants, read-only and legacy continuity")

        try:
            guest.expect(r"# $")
            shell(guest, "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
                  "ip link set lo up && ip link set eth0 up && "
                  f"ip addr add {LAN}/24 dev eth0 && printf 'eth0 {LAN} static\n' >/run/interface && "
                  "/usr/sbin/revival-state start && cp /etc/passwd /run/baseline-passwd && "
                  "test -b /dev/sdb && test -b /dev/sdc && "
                  "mdadm --create /dev/md0 --metadata=1.0 --level=1 --raid-devices=2 "
                  "--assume-clean --run /dev/sdb /dev/sdc && mkfs.ext4 -q /dev/md0 && "
                  f"mount -t ext4 /dev/md0 {DATA} && printf 'revival access fixture\n' >{DATA}/probe && "
                  f"chown revival:revival {DATA} && cp {DATA}/probe /run/payload && umount {DATA} && "
                  f"mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 {DATA}")
            published_before = None
            if args.overlay:
                shell(guest, "/usr/sbin/revival-accounts --initial-web-admin && id -Gn admin | grep -qw revival-admin")
                published_before = next(line.strip() for line in shell(
                    guest, "/usr/sbin/revival-accounts --published").splitlines()
                    if len(line.strip()) == 64 and all(c in "0123456789abcdef" for c in line.strip()))
            shell(guest, f"umask 077; mkdir -p /run/revival-smb/state {PASSDB}/private {PASSDB}/state && "
                  f"sed -e 's|^    private dir = .*|    private dir = {PASSDB}/private|' "
                  f"-e 's|^    state directory = .*|    state directory = {PASSDB}/state|' "
                  "/etc/revival/smb-read-only.conf >/run/smb-owner.conf")
            pw = {name: secrets.token_urlsafe(18) for name in ("revival", "reader", "writer", "new")}
            secret_file("/run/smb-password", pw["revival"] + "\n" + pw["revival"] + "\n")
            shell(guest, "smbpasswd -c /run/smb-owner.conf -s -a revival </run/smb-password && "
                  f"rm /run/smb-password && {SMB} enable && {SMB} start")
            for name in ("revival", "reader", "writer"):
                authorization(name, pw[name])
            smb("revival", "ls")

            initial = state()
            assert initial["users"] == [] and initial["share"] == "data" and not initial["writable"], initial
            change("create", "root", initial["revision"], permission="write", password=pw["reader"], code=2)
            change("create", "operator", initial["revision"], permission="write", password=pw["reader"], code=2)
            change("create", "reader", initial["revision"], permission="read", password=pw["reader"])
            change("create", "writer", initial["revision"], permission="write", password=pw["writer"], code=3)
            change("create", "writer", state()["revision"], permission="write", password=pw["writer"])
            users = state()["users"]
            assert [(user["name"], user["permission"]) for user in users] == [
                ("reader", "read"), ("writer", "write")]
            if args.overlay:
                assert [(user["uid"], user["gid"]) for user in users] == [(2000, 65534), (2001, 65534)]
                assert state()["file_identity"] == "shared" and state()["filesystem_user"] == "revival"
            shell(guest, "cmp -s /run/baseline-passwd /run/revival-smb/access-passwd-base && "
                  "grep -qx 'reader:!:2000:65534:Revival SMB:/:/bin/false' /etc/passwd && "
                  "grep -qx 'writer:!:2001:65534:Revival SMB:/:/bin/false' /etc/passwd && "
                  "awk '$5==\"/etc/passwd\" && $6~/^ro(,|$)/ {ok=1} END {exit !ok}' /proc/self/mountinfo")
            smb("reader", "get probe /run/smb-proof")
            shell(guest, "cmp /run/payload /run/smb-proof")
            smb("reader", "put /run/payload read-denied", succeeds=False)
            smb("writer", "put /run/payload ro-denied", succeeds=False)
            print("PASS owner compatibility, account creation, stale revision, authentic read, and RAID read-only protection")

            # Writable ACL fixture: original system write transition needs TS419
            # thermal readiness and hardware serials. Use the private disposable
            # QEMU array, the real rendered policy, and unmodified Samba.
            shell(guest, f"{SMB} stop && umount {DATA} && mdadm --readwrite /dev/md0 && "
                  f"mount -t ext4 /dev/md0 {DATA} && "
                  "sed 's/^    read only = yes$/    read only = no/' "
                  "/run/revival-smb/smb-read-only.conf >/run/smb-writable-fixture.conf && "
                  "/usr/sbin/smbd -D -s /run/smb-writable-fixture.conf "
                  f"--option=interfaces={LAN} && sleep 1")
            smb("reader", "put /run/payload access-denied", succeeds=False)
            smb("writer", "put /run/payload write-proof")
            shell(guest, f"cmp /run/payload {DATA}/write-proof && test ! -e {DATA}/access-denied && "
                  f"kill -TERM $(pidof smbd) && sleep 1 && ! pidof smbd && umount {DATA} && "
                  f"mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 {DATA}")
            print("PASS native Samba read/write permissions on disposable writable fixture")

            shell(guest, "umount /etc/passwd && "
                  "rm /run/revival-smb/access-passwd /run/revival-smb/access-passwd-base && "
                  f"cmp /run/baseline-passwd /etc/passwd && {SMB} start")
            smb("writer", "ls")
            change("permission", "writer", state()["revision"], permission="read")
            assert state()["users"][1]["permission"] == "read"
            change("password", "writer", state()["revision"], password=pw["new"])
            smb("writer", "ls", succeeds=False)
            authorization("writer", pw["new"])
            smb("writer", "ls")
            shell(guest, "mkfifo /run/reader.fifo && exec 6<>/run/reader.fifo")
            shell(guest, f"smbclient //{LAN}/data -A /run/reader.auth -m SMB3 --client-protection=encrypt "
                  "<&6 >/run/open-session.log 2>&1 & :")
            shell(guest, "printf 'ls\n' >&6 && "
                  "for trial in 1 2 3 4 5; do "
                  "smbstatus -s /run/revival-smb/smb-read-only.conf -b 2>/dev/null | grep -wq reader && break; "
                  "sleep 1; done; smbstatus -s /run/revival-smb/smb-read-only.conf -b | grep -w reader")
            change("revoke", "reader", state()["revision"])
            assert [(user["name"], user["permission"]) for user in state()["users"]] == [("writer", "read")]
            shell(guest, "printf 'get probe /run/forbidden-after-revoke\nquit\n' >&6 && "
                  "sleep 1 && test ! -e /run/forbidden-after-revoke && exec 6>&-")
            smb("reader", "ls", succeeds=False)
            smb("revival", "ls")
            if published_before:
                shell(guest, f"test \"$(/usr/sbin/revival-accounts --published)\" = {published_before} && "
                      "id -Gn admin | grep -qw revival-admin")
            if args.native_samba:
                linked_test(pw)
            if args.group_samba:
                group_share_test()
                if persist:
                    return
            shell(guest, "! grep -q '^reader:' /etc/passwd && "
                  f"{SMB} stop && umount {DATA} && mdadm --stop /dev/md0")
            print("PASS reconstructed identities, permission changes, password rotation, revocation and preserved owner")
        finally:
            guest.close(force=True)

    assert digest(args.disk) == previous_digest, "source disk changed despite QEMU snapshot"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("qemu", "kernel", "dtb", "dtc", "disk", "log"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--overlay", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--native-samba", action="store_true")
    parser.add_argument("--group-samba", action="store_true")
    parser.add_argument("--group-files", action="store_true")
    parser.add_argument("--private-areas", action="store_true",
                        help="use a disposable private area on the existing synthetic RAID1")
    parser.add_argument("--private-groups-only", action="store_true",
                        help="two disposable linked users and one test group without ordinary grants")
    parser.add_argument("--separate-test-volume", action="store_true",
                        help="control built with REVIVAL_SEPARATE_TEST_VOLUME and extra SCSI drive")
    args = parser.parse_args()
    if args.private_groups_only and (not args.private_areas or args.separate_test_volume):
        parser.error("--private-groups-only requires --private-areas on the existing RAID")
    if args.separate_test_volume and not args.private_areas:
        parser.error("--separate-test-volume requires --private-areas")
    if args.private_areas and not (args.group_samba and args.group_files):
        parser.error("--private-areas requires --group-samba --group-files")
    if (args.native_samba or args.group_samba) and not args.overlay:
        parser.error("--native-samba and --group-samba require the updated overlay")
    if args.group_files and not args.group_samba:
        parser.error("--group-files requires --group-samba")
    if bool(args.overlay) != bool(args.root):
        parser.error("--overlay and --root must be supplied together")
    with tempfile.TemporaryDirectory(prefix="revival-access-qemu-") as temporary:
        test(args, Path(temporary))
