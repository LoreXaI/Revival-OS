"""Private SMB checks for the disposable drives of test-access-qemu."""
import json


def exercise(guest, shell, put_text, smb, accounts, policy, file_request, lan, separate, record_mount, groups_only=False):
    data = "/srv/revival/data"
    private = "/srv/revival/private" if separate else data + "/.revival:private/areas"
    rw = f"umount {data} && mdadm --readwrite /dev/md0 && mount -t ext4 -o errors=remount-ro /dev/md0 {data}"
    ro = f"umount {data} && mdadm --readonly /dev/md0 && mount -t ext4 -o ro,noload /dev/md0 {data}"
    service = "/usr/sbin/revival-smb-read-only"
    access = "/usr/sbin/revival-access"

    def run(command):
        return shell(guest, command)

    group = next(row for row in policy()["groups"] if row["name"] == "editors")
    gid = group["gid"]
    name = f"Privato-{gid}"
    root = f"{private}/g{gid}"

    def change(mode, *, revision=None, code=0, **extra):
        request = {"revision": revision or policy()["revision"],
                   "private_area": {"group": "editors", "gid": gid, "mode": mode, **extra}}
        put_text(guest, "/run/area.json", json.dumps(request))
        reply = run(f"{access} shares-apply </run/area.json >/run/response; result=$?; "
                    f"cat /run/response; test \"$result\" = {code}")
        return json.loads(next(line for line in reply.splitlines() if line.startswith("{")))

    assert policy()["private_volume"] == "unavailable"
    assert change("write", code=4)["error"] == "private_area_unavailable"
    if separate:
        run(f"test -b /dev/sdd && mkfs.ext4 -q /dev/sdd && "
            f"mount -t ext4 -o nosuid,nodev,noexec /dev/sdd {private} && chmod 0711 {private}")
    else:
        prepare = "/usr/sbin/revival-raid-read-write prepare-private"
        run(f"{service} stop && {rw} && "
            "seqnum=$(cat /sys/class/block/md0/diskseq) && dev=$(cat /sys/class/block/md0/dev) && "
            "uuid=$(mdadm --detail --export /dev/md0 | sed -n 's/^MD_UUID=//p') && "
            "fs=$(dumpe2fs -h /dev/md0 2>/dev/null | awk '/^Filesystem UUID:/ {print $3}') && "
            f'mid=$(awk \'$5=="{data}" {{print $1}}\' /proc/self/mountinfo) && '
            'test -n "$fs" && printf "%s %s %s %s %s\\n" "$seqnum" "$dev" "$uuid" "$fs" "$mid" '
            '>/run/revival-raid-write.owner')
        for lock in ("storage-layout-power.lock", "raid-startup.lock", "media.service.lock"):
            run(f"(exec 9>/run/revival-{lock}; flock -n 9 && ! {prepare}) && "
                f"test ! -e {data}/.revival:private")
        run(prepare)
        run(f"! {prepare}")
        recover = "/usr/sbin/revival-raid-read-write reconcile-private"
        run(f"! {recover}")
        print("PASS provisioning excludes power, RAID and media transitions")
    initial = policy()
    assert initial["private_volume"] == "ready", initial
    assert change("write", code=2, directory="Team")["error"] == "private_area_invalid"
    assert change("write", code=4, gid=gid+1)["error"] == "private_area_unavailable"
    if not separate:
        # Simulate the failure boundary after recording the intent on p2.
        # Only the fixture removes its own empty blocking directory.
        run(f"mkdir {root} && chmod 0700 {root}")
        assert change("write", code=4)["error"] == "private_area_pending"
        pending = policy()["private_areas"][0]
        assert pending["pending"] and pending["mode"] == "off" and not pending["available"]
        assert not pending["members"] and "token" not in pending
        assert change("cancel", code=3)["error"] == "private_area_pending"
        run(f"rmdir {root}")
        assert not change("cancel")["private_areas"]
        assert change("cancel", code=3)["error"] == "private_area_conflict"
        run(f"mkdir {root} && chmod 0700 {root}")
        assert change("write", code=4)["error"] == "private_area_pending"
        run(f"test $(stat -c %a {root}) = 700 && rmdir {root} && mkdir {data}/Legacy && chmod 0755 {data}/Legacy")
    out = change("write")
    assert out["private_areas"] == [{"group": "editors", "gid": gid, "name": name,
                                     "mode": "write", "available": True, "members": ["hugo"]}], out
    assert change("read", code=3, revision=initial["revision"])["error"] == "samba_shares_revision_conflict"
    if not separate:
        run(f"{ro} && {service} start")
    smb("hugo", "ls", share=name)
    if not separate:
        catalog = "/var/lib/revival-state/samba/private-areas-v1.json"
        run(f"{service} stop && mv {catalog} {catalog}.saved && printf '[]' >{catalog} && "
            f"chmod 0600 {catalog} && {service} start")
        invalid = policy()
        assert invalid["private_catalog_error"] and invalid["private_areas"] == []
        assert change("read", code=4)["error"] == "private_area_unavailable"
        smb("revival", "ls")
        smb("hugo", "ls", succeeds=False, share=name)
        run(f"{service} stop && mv {catalog}.saved {catalog} && {service} start")
        smb("hugo", "ls", share=name)
        print("PASS pending retry and corrupt catalog isolated from ordinary Samba")
    for login in ("revival", "writer", "gloria"):
        smb(login, "ls", succeeds=False, share=name)
    if groups_only:
        for actor in ("hugo", "gloria"):
            smb(actor, "ls", succeeds=False)
    smb("hugo", "put /run/payload denied", succeeds=False, share=name)
    assert all(row["name"] != name for row in file_request("hugo", "list", {}))
    print("PASS private volume required, managed GID, revision, owner exclusion, RO and Files scope")

    # As in the writable legacy test, isolate the SMB renderer from the board write guard.
    run(f"{service} stop")
    if not separate:
        run(rw)
    run("sed 's/^    read only = yes$/    read only = no/' /run/smb-owner.conf >/run/private-rw.conf && "
        "chmod 0600 /run/private-rw.conf && "
        f"{access} --render /run/private-rw.conf no && "
        f"/usr/sbin/smbd -D -s /run/private-rw.conf --option=interfaces={lan} && sleep 1")
    smb("hugo", "put /run/payload private-file", share=name)
    smb("hugo", "mkdir nested", share=name)
    smb("hugo", "put /run/payload nested/item", share=name)
    run(f"cmp /run/payload {root}/private-file && "
        f"test \"$(stat -c '%u:%g:%a' {root})\" = 0:{gid}:2770 && "
        f"test \"$(stat -c '%u:%g:%a' {root}/nested)\" = $(id -u hugo):{gid}:2770 && "
        f"test \"$(stat -c '%u:%g:%a' {root}/nested/item)\" = $(id -u hugo):{gid}:660")
    if not separate:
        run(f"/usr/sbin/test-private-identity {root}/private-file")
        smb("revival", "mkdir control-folder")
        run(f"test -d {data}/control-folder")
        smb("revival", "rename control-folder renamed-folder")
        run(f"test -d {data}/renamed-folder && test ! -e {data}/control-folder")
        smb("revival", "rmdir renamed-folder")
        run(f"test ! -e {data}/renamed-folder")
        # smbclient may exit successfully even if remote mkdir/rmdir failed.
        for operation in ("rename .revival:private moved", "rmdir .revival:private"):
            run(f"smbclient //{lan}/data -A /run/revival.auth -m SMB3 --client-protection=encrypt "
                f"-c '{operation}' >/run/parent.log 2>&1; grep -q NT_STATUS_ /run/parent.log")
        run(f"test ! -e {data}/moved && cmp /run/payload {root}/private-file")
        print("PASS writable parent, reserved inode, service, author without traversal and app identities")
    smb("hugo", "get private-file /run/private-copy", share=name)
    run("cmp /run/payload /run/private-copy && kill -TERM $(pidof smbd) && sleep 1 && ! pidof smbd")
    if separate:
        run(f"umount {private} && mount -t ext4 -o nosuid,nodev,noexec /dev/sdd {private} && {service} start")
    else:
        run(f"{ro} && {service} start")
        assert policy()["private_volume"] == "read-only"
        smb("hugo", "get .revival:private/areas/g%d/private-file /run/through-parent" % gid,
            succeeds=False)
        run("test ! -e /run/through-parent")
        record_mount()
        for actor, admin in (("admin", True), ("hugo", False)):
            available = file_request(actor, "list", {}, admin=admin)
            if groups_only and not admin:
                assert not available
                continue
            assert any(r["name"] == "data" for r in available)
            assert all(r["name"] != name for r in available)
            parent = file_request(actor, "list", {"share": "data"}, admin=admin)
            assert "probe" in [entry["name"] for entry in parent["entries"]]
            for body in ({"share": "data", "path": ".revival:private"},
                         {"share": "data", "path": f".revival:private/areas/g{gid}"},
                         {"share": name}):
                assert file_request(actor, "list", body, code=6, admin=admin)["error"] == "forbidden"
        print("PASS Files respects ordinary grants and excludes private paths for both actors")
    print("PASS encrypted native SMB writer UID, setgid inheritance, data integrity and remount")
    assert change("read")["private_areas"][0]["mode"] == "read"
    smb("hugo", "get private-file /run/checked", share=name)
    run("cmp /run/payload /run/checked")
    run("mkfifo /run/area.fifo && exec 6<>/run/area.fifo")
    run(f"smbclient //{lan}/{name} -A /run/hugo.auth -m SMB3 --client-protection=encrypt "
        "<&6 >/run/area-session.log 2>&1 & :")
    run("printf 'get private-file /run/before-revoke\\n' >&6 && "
        "for trial in 1 2 3 4 5; do test -f /run/before-revoke && break; sleep 1; done; "
        "cmp /run/payload /run/before-revoke")
    accounts("group-members", name="editors", members=[])
    run("printf 'get private-file /run/after-revoke\\nquit\\n' >&6 && sleep 1 && "
        "test ! -e /run/after-revoke && exec 6>&-")
    smb("hugo", "ls", succeeds=False, share=name)
    assert policy()["private_areas"][0]["members"] == []
    accounts("group-members", name="editors", members=["gloria"])
    smb("gloria", "get private-file /run/other-member", share=name)
    run("cmp /run/payload /run/other-member")
    smb("hugo", "ls", succeeds=False, share=name)
    assert change("off")["private_areas"][0]["members"] == []
    smb("gloria", "ls", succeeds=False, share=name)
    assert change("read")["private_areas"][0]["members"] == ["gloria"]
    run(f"{service} stop && mkdir /run/area-alias && mount --bind {root} /run/area-alias && {service} start")
    assert not policy()["private_areas"][0]["available"]
    smb("gloria", "ls", succeeds=False, share=name)
    smb("revival", "ls")
    run(f"{service} stop && umount /run/area-alias && cmp /run/payload {root}/private-file")
    if separate:
        run(f"umount {private}")
        assert not policy()["private_areas"][0]["available"]
    else:
        assert policy()["private_areas"][0]["available"]
    run(f"{service} start")
    assert change("off")["private_areas"][0]["mode"] == "off"
    smb("revival", "ls")
    print("PASS private revocation with open session, membership replacement, off and alias rejection")
    if not separate and not groups_only:
        assert change("read")["private_areas"][0]["members"] == ["gloria"]
    return name
