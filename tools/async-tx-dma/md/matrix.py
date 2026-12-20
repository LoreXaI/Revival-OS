"""One disposable VersatilePB boot per MD case. No hardware targets or TAP."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess as sp
import tempfile

import pexpect

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
NATIVE = REPO / "buildroot/full-system/storage-layout/test-native-raid-modes-qemu.py"
FIXTURE = runpy.run_path(str(NATIVE))
MD = FIXTURE["MD"]
MOUNT = "/srv/revival/data"
CASES = ("raid5-3", "raid5-4", "raid6-4", "single-ext4", "raid1-pair",
         "raid0-2", "raid0-3", "raid0-4", "raid1-2", "raid1-3", "raid1-4", "raid10-4")
ROOT = "65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc"
DTB = "c206bc0262f5573d19b640473b989c6b72a35b3171c70ff33add562e951cd216"
REL = "6.12.119-arm926-xor-lab"


def digest(path):
    if not path.is_file():
        raise ValueError(f"regular file required: {path.name}")
    with path.open("rb") as f:
        h = sha256()
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


def require(condition, why):
    if not condition:
        raise ValueError(why)


def block(i):
    # Different contents on adjacent pages. Each page has an on-guest ordinal.
    return f"{i:08d}".encode() * 512


def stream(count, start=0):
    return ("awk 'BEGIN {for (i=%d;i<%d;i++) {x=sprintf(\"%%08d\",i); "
            "for (j=0;j<9;j++) x=x x; printf(\"%%s\",x)}}'" % (start, start+count))


def geometry(case):
    level, n = case.split("-")
    members = {"pair": 2, "ext4": 1}.get(n) or int(n)
    losses = {"raid5": 1, "raid6": 2}.get(level, 0)
    return level, members, losses


def run_guest(cmd, qemu, log, case):
    level, count, losses = geometry(case)
    names = [f"sd{chr(98+i)}3" for i in range(count+losses)]
    module = f"/dev/sd{chr(98+count+losses)}"
    active = names[:count]
    assembled = level != "single"
    redundant = level not in ("single", "raid0")
    device = "/dev/md0" if assembled else "/dev/sdb3"
    metadata = "1.0" if case == "raid1-pair" else "1.2" if assembled else None
    status = dict(case=case, disks=count, metadata=metadata, level=level,
                  recovery_new_members=0, checks=0, counters={}, sha_checks=0)
    guest = pexpect.spawn(str(qemu), cmd, encoding="utf-8", codec_errors="replace", timeout=60)
    guest.delaybeforesend = .015
    guest.logfile_read = log

    def sh(command):
        return FIXTURE["shell"](guest, command)

    def verify(path, expected):
        sh(f"sha256sum {path} | grep -q '^{expected} '")
        status["sha_checks"] += 1

    def healthy():
        sh(FIXTURE["WAIT"] + " && " + FIXTURE["health"](count))

    def check_array():
        sh(f"echo check >{MD}/sync_action")
        healthy()
        sh(f'test "$(cat {MD}/last_sync_action)" = check && grep -qx 0 {MD}/mismatch_cnt')
        status["checks"] += 1

    def members(rows):
        return " ".join("/dev/" + m for m in rows)

    def snapshot(label, devices=None):
        if devices is None:
            devices = (["md0"] if assembled else []) + active
        text = sh(f"for d in {' '.join(devices)}; do set -- $(cat /sys/class/block/$d/stat); "
                  'echo QSTAT "$d" "$3" "$7"; done')
        data = {dev:(int(a),int(b)) for dev,a,b in re.findall(
            r"(?m)^QSTAT (\w+) (\d+) (\d+)\r?$", text.replace("\r", ""))}
        require(set(data) == set(devices), "block accounting " + label)
        status["counters"][label] = data
        return data

    try:
        guest.expect(r"# $")
        sh("export PATH=/usr/sbin:/usr/bin:/sbin:/bin && umask 077 && "
           "mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
           "dmesg -n 1 && grep -q ' / ext4 ro,' /proc/mounts && "
           f'test "$(uname -r)" = {REL} && test ! -e /sys/block/md0 && '
           f"mount -o ro,noload {module} /lib/modules && "
           "(cd /lib/modules && sha256sum -c modules.sha256) && mdadm --version && "
           'test -d /sys/class/dma && test -z "$(ls -A /sys/class/dma)"')
        modules = FIXTURE["modules_for"](level)
        if modules:
            sh("modprobe " + Path(modules[-1]).stem)
            for path in modules:
                sh("grep -q '^" + Path(path).stem.replace("-", "_") + " ' /proc/modules")
        status.update(modules=[Path(x).stem for x in modules], dma_channels=0)
        if assembled:
            bitmap = " --bitmap=none" if redundant else ""
            layout = " --layout=n2" if level == "raid10" else ""
            chunk = "" if level == "raid1" else " --chunk=64"
            sh(f"mdadm --create /dev/md0 --metadata={metadata} --level={level} --raid-devices={count}"
               f"{layout}{chunk}{bitmap} --run {members(active)}")
            if redundant:
                healthy()
            else:
                sh(f"test ! -e {MD}/sync_action")
        else:
            sh("test ! -e /sys/class/block/sdb3/md/sync_action")
        # 384 KiB covers 128 and 192 KiB data stripes exactly. No filesystem
        # yet. The 4 KiB update starts one page into the first stripe.
        full = b"".join(block(i) for i in range(96))
        patched = full[:4096] + block(4097) + full[8192:]
        status.update(raw_full_sha256=sha256(full).hexdigest(),
                      raw_partial_sha256=sha256(patched).hexdigest())
        sh(stream(96) + " >/run/raw && " + stream(1, 4097) + " >/run/change")
        for partial, target in [(False, "raw_full_sha256"), (True, "raw_partial_sha256")]:
            args = "change bs=4096 seek=1" if partial else "raw bs=393216"
            sh(f"dd if=/run/{args} of={device} oflag=direct conv=notrunc,fsync && "
               f"dd if={device} of=/run/read-back bs=4096 count=96 iflag=direct")
            verify("/run/read-back", status[target])
        if losses:
            check_array()
        # Filesystem data stay on disk throughout recovery and reassembly.
        path = MOUNT + "/payload"
        sh(f"mkfs.ext4 -q -F {device} && mount {device} {MOUNT} && "
           f"{stream(1024)} >{path} && sync")
        payload = b"".join(block(i) for i in range(1024))
        verify(path, sha256(payload).hexdigest())
        sh(f"dd if=/run/change of={path} bs=4096 seek=17 conv=notrunc,fsync && sync")
        payload = payload[:17*4096] + block(4097) + payload[18*4096:]
        status["file_sha256"] = sha256(payload).hexdigest()
        before = snapshot("direct_before")
        sh(f"dd if={path} of=/run/read-back bs=65536 count=64 iflag=direct")
        after = snapshot("direct_after")
        sectors = sum(after[m][0]-before[m][0] for m in active)
        require(sectors >= 8192, "direct I/O not seen")
        verify("/run/read-back", status["file_sha256"])
        sh(f"umount {MOUNT}")
        if losses:
            removed = members(active[-losses:])
            sh(f"mdadm --manage /dev/md0 --fail {removed} --remove {removed} && "
               f"grep -qx {losses} {MD}/degraded && mount -o ro,noload /dev/md0 {MOUNT} && "
               f"dd if={path} of=/run/read-back bs=65536 count=64 iflag=direct")
            verify("/run/read-back", status["file_sha256"])
            snapshot("new_before", names[count:])
            sh(f"umount {MOUNT} && mdadm --manage /dev/md0 --add {members(names[count:])}")
            active = active[:-losses] + names[count:]
            healthy()
            sh(" && ".join(f"grep -qw in_sync {MD}/dev-{m}/state" for m in active))
            new = snapshot("new_after", names[count:])
            require(all(new[m][1] - status["counters"]["new_before"][m][1] >= 8192
                        for m in names[count:]), "no rebuild traffic on new members")
            status["recovery_new_members"] = losses
        if redundant:
            snapshot("check_before")
            check_array()
            snapshot("check_after")
        sh(f"e2fsck -fn {device}")
        if assembled:
            sh(f"mdadm --stop /dev/md0 && mdadm --assemble --readonly --config=/dev/null "
               f"/dev/md0 {members(active)} && grep -qx 1 /sys/class/block/md0/ro")
        sh(f"mount -o ro,noload {device} {MOUNT}")
        verify(path, status["file_sha256"])
        sh(f"umount {MOUNT}" + (" && mdadm --stop /dev/md0" if assembled else ""))
        sh('test ! -e /sys/block/md0 && test -z "$(ls -A /sys/class/dma)" && '
           'umount /lib/modules && sync && ! dmesg | grep -E "BUG:|WARNING: CPU:|Oops:|Kernel panic"')
        guest.sendline("reboot -f")
        guest.expect(pexpect.EOF, timeout=30)
        guest.close()
        require(guest.exitstatus == 0, "guest did not stop cleanly")
        return dict(status, reassembled_ro=assembled, e2fsck=True, clean_exit=True)
    finally:
        if not guest.closed:
            guest.close(force=True)


def run(args, lab, case):
    level, count, losses = geometry(case)
    root = lab / "r4-root-md/candidate.ext4"
    dtb = lab / "legacy-compat/out/phase5-services-qemu/versatile-pb.dtb"
    qemu = lab / "legacy-compat/out/revival-smb-state-final.aoC5wNtE/qemu-system-arm"
    profile = args.build / args.profile
    kernel = profile / "kernel/arch/arm/boot/zImage"
    image = profile / "modules.ext4"
    require(digest(root) == ROOT and digest(dtb) == DTB, "incorrect r4 or VersatilePB image")
    sp.run(["sha256sum", "--status", "-c", "SHA256SUMS"], cwd=profile, check=True)
    destination = profile / (case + ".json")
    require(not destination.exists(), "case already recorded")
    with tempfile.TemporaryDirectory(dir=profile) as base:
        folder = Path(base)
        cmd = ["-M", "versatilepb", "-cpu", "arm926", "-m", "256", "-nographic",
               "-nic", "none", "-audio", "none", "-no-reboot", "-monitor", "none",
               "-kernel", str(kernel), "-dtb", str(dtb), "-append",
               "root=/dev/sda rootwait ro rootflags=noload console=ttyAMA0,115200 init=/bin/sh panic=-1",
               "-drive", f"file={root},if=scsi,format=raw,snapshot=on", "-device", "lsi53c895a,id=fixture"]
        for i in range(count+losses+1):
            mod = i == count+losses
            disk = image if mod else folder / f"member-{i}.raw"
            if not mod:
                FIXTURE["mbr_disk"](disk, 32*1024**2, [(0,0,0), (0,0,0), (0xfd,2048,62464)])
            cmd += ["-drive", f"file={disk},id=m{i},if=none,format=raw,readonly={'on' if mod else 'off'}",
                    "-device", f"scsi-hd,bus=fixture.0,drive=m{i},serial=TEMP-{i}"]
        log = profile / f"{case}.log"
        with log.open("w") as stream:
            result = run_guest(cmd, qemu, stream, case)
    require(digest(root) == ROOT, "root changed")
    result.update(profile=args.profile, root_sha256=ROOT, dtb_sha256=DTB, kernel_sha256=digest(kernel),
                  modules_manifest_sha256=digest(profile / "modroot/lib/modules/modules.sha256"),
                  log_sha256=digest(log), runner_sha256=digest(Path(__file__)))
    destination.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("PASS", args.profile, case, result["checks"], "checks", flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("lab", type=Path)
    cli.add_argument("build", type=Path)
    cli.add_argument("profile", choices=["OFF", "ON"])
    cli.add_argument("cases", nargs="*")
    a = cli.parse_args()
    a.build = a.build.resolve()
    for name in a.cases or CASES:
        require(name in CASES, "unknown case")
        require(shutil.disk_usage(a.build).free > 5*1024**3, "space reserve")
        run(a, a.lab.resolve(), name)
