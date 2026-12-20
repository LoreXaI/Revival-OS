"""ARM926 service and MD lab adapter. All media used for writing are temporary."""
import hashlib
import json
import os
from pathlib import Path
from contextlib import contextmanager
import re
import runpy
import subprocess as sp
import tempfile
import time
import uuid
from types import SimpleNamespace

import pexpect

from .member import Member, MIB
from io_fixture import digest_for, generate_command
from receipts import receipts

REPO = next((p for p in Path(__file__).resolve().parents if (p / "buildroot/phase5").is_dir()), Path.cwd())
RELEASE = runpy.run_path(str(REPO / "buildroot/full-system/test-release-qemu.py"))
FIX = runpy.run_path(str(REPO / "buildroot/phase5/test-services-qemu.py"))
MANIFEST = Path(__file__).resolve().parents[1] / "inputs.json"
MOUNT = "/srv/revival/data"
LEVELS = {"raid1": 2, "single": 1, "raid0": 2, "raid5": 3}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def verify(paths, root_key):
    out = {}
    pin = json.loads(MANIFEST.read_text())["sha256"]
    for key in ("qemu", "dtc", "kernel", "dtb", root_key):
        path = Path(paths[key])
        require(path.is_file(), f"expected regular file for {key}")
        digest = RELEASE["sha256"](path)
        require(digest == pin[key], f"{key} does not match ARM926 lab")
        out["root" if key == root_key else key] = digest
    return out


class Console(SimpleNamespace):
    @contextmanager
    def window(self, name):
        begin = time.monotonic_ns()
        try:
            yield
        except Exception as exc:
            if not hasattr(exc, "qk_stage"):
                exc.qk_stage = name
            raise
        self.windows[name] = [begin, time.monotonic_ns()]

    def available(self):
        return int(re.search(r"(?m)^MemAvailable:\s+([0-9]+)", self.sh("grep ^MemAvailable /proc/meminfo"))[1])

    def sh(self, cmd, timeout=60):
        # Keep serial responses bounded. Do not retain console transcripts or
        # report the command string (services can provision ephemeral secrets).
        require("\n" not in cmd and len(cmd) < 3900, "serial command length")
        tag = hashlib.sha256(cmd.encode()).hexdigest()[:10]
        try:
            self.guest.sendline(cmd + "; printf '\\nQK_RC_%d\\n' $?")
            self.guest.expect(r"\r*\nQK_RC_(\d+)\r*\n", timeout=timeout)
        except pexpect.TIMEOUT:
            raise TimeoutError(f"guest command {tag} timed out") from None
        except pexpect.EOF:
            raise EOFError(f"guest stopped at command {tag}") from None
        data = self.guest.before.replace("\r", "")
        if self.guest.match.group(1) != "0":
            raise RuntimeError(f"guest command {tag} failed (status {self.guest.match.group(1)})")
        require(len(data) <= 65536, "oversize console response")
        return data


def make_state(root, state):
    with state.open("xb") as f:
        f.truncate(256*MIB)
    uuid_text = sp.check_output(["debugfs", "-R", "cat /etc/revival/state-uuid", root],
                                stderr=sp.DEVNULL, text=True, timeout=10)
    sp.run(["mkfs.ext4", "-q", "-F", "-E", "root_owner=0:0,root_perms=0700",
            "-U", str(uuid.UUID(uuid_text.strip())), state], timeout=20, check=True)


def seed_dtb(paths, dtb):
    tree = sp.check_output([paths["dtc"], "-q", "-I", "dtb", "-O", "dts",
                            paths["dtb"]], text=True, timeout=10)
    require(tree.count("\tchosen {") == 1 and "rng-seed" not in tree, "unexpected DTB")
    tree = tree.replace("\tchosen {", f"\tchosen {{\n\t\trng-seed = [{os.urandom(64).hex(' ')}];")
    sp.run([paths["dtc"], "-q", "-I", "dts", "-O", "dtb", "-o", dtb, "-"],
           input=tree, text=True, check=True, timeout=10)


def prepare(ctx, root, disks):
    work, paths = ctx.work, ctx.paths
    state = work / "state.ext4"
    make_state(root, state)
    disk = work / "test.raw"
    RELEASE["make_disk"](root, state, disk)
    RELEASE["check_root"](root, disk)
    dtb = work / "seeded.dtb"
    seed_dtb(paths, dtb)
    # Match the r4 service fixture. Snapshot only the root/state disk. A
    # machine-wide snapshot would hide writes from the per-member capture.
    cli = ["-M", "versatilepb", "-cpu", "arm926", "-smp", "1", "-m", "256",
           "-nographic", "-no-reboot", "-audio", "none", "-monitor", "none",
           "-kernel", str(paths["kernel"]), "-dtb", str(dtb),
           "-drive", f"file={disk},if=scsi,format=raw,snapshot=on",
           "-append", "console=ttyAMA0,115200 root=/dev/sda1 rootwait ro rootflags=noload init=/bin/sh panic=-1",
           "-netdev", f"user,id=lab,restrict=on,hostfwd=tcp:127.0.0.1:{ctx.port}-:445",
           "-device", "rtl8139,netdev=lab,romfile="]
    if "network" in ctx.scenario:
        import net_guest
        net_guest.options(ctx, cli, RELEASE["free_local_port"])
    for member in disks:
        member.listen()
        cli += member.cli()
    ctx.guest = pexpect.spawn(str(paths["qemu"]), cli, timeout=45, encoding="utf-8",
                              codec_errors="replace", env=dict(os.environ, TMPDIR=str(work)))
    if hasattr(ctx, "guard"):
        ctx.guest.logfile_read = ctx.guard
    ctx.guest.delaybeforesend = .01
    for member in disks:
        member.thread.start()
    try:
        ctx.guest.expect(r"# $")
    except pexpect.ExceptionPexpect:
        raise RuntimeError("guest did not boot: " + ctx.guest.before[-300:]) from None
    ctx.sh("mount -t proc proc /proc && mount -t sysfs sysfs /sys && mount -t tmpfs tmpfs /run && "
           "ip link set lo up && ip link set eth0 up && ip addr add 10.0.2.15/24 dev eth0 && "
           "printf 'eth0 10.0.2.15 static\\n' >/run/interface && revival-state start && umask 077")
    FIX["put_text"](ctx.guest, "/run/thermal-fixture", '#!/bin/sh\ntest "$#:$1" = 1:ready')
    ctx.sh("chmod 0755 /run/thermal-fixture && mount --bind /run/thermal-fixture /usr/sbin/revival-thermal && "
           "touch /run/revival-raid-startup.lock")
    report = ctx.sh("uname -r && readlink -f /sys/class/net/eth0/device/driver && cat /proc/cpuinfo && "
                    "grep ^MemTotal /proc/meminfo && cat /proc/filesystems && smbd -V && "
                    "sha256sum /usr/sbin/smbd /usr/lib/libgnutls.so.30.42.0 "
                    "/usr/sbin/revival-storage-maintenance /usr/libexec/revival/storage-maintenance-md")
    require("6.12.119-arm926-md-lab" in report and "/drivers/8139cp" in report and
            "ARM926" in report and "Versatile" in report, "guest profile mismatch")
    mem = int(re.search(r"MemTotal:\s+([0-9]+)", report)[1])
    require(224*1024 <= mem < 256*1024, "unexpected available memory")
    versions = {path: sha for sha, path in re.findall(r"(?m)^([a-f0-9]{64})  (/\S+)$", report)}
    require(len(versions) == 4, "missing guest fingerprints")
    versions["samba"] = re.search(r"(?m)^Version (\S+)", report)[1]
    ctx.sh("test \"$(cat /sys/devices/system/cpu/online)\" = 0 && "
           "awk '$2==\"/\" && $3==\"ext4\" && $4~/^ro,/ {found=1} END{exit !found}' /proc/mounts")
    return dict(kernel_release="6.12.119-arm926-md-lab", machine="versatilepb", cpu="arm926",
                cpus=1, ram_mib=256, driver="8139cp", versions=versions,
                guest_memtotal_kib=mem, tracefs=bool(re.search(r"(?m)\btracefs$", report)),
                check_begin_cs=None, check_end_cs=None, seeded_dtb_sha256=RELEASE["sha256"](dtb))


def provision(ctx, geometry, members):
    ctx.sh(" && ".join(f"test -b /dev/{m}" for m in members))
    metadata = None
    offsets = {m: 0 for m in members}
    md = geometry != "single"
    volume = "md0" if md else "sdb"
    if md:
        metadata = "1.0" if geometry == "raid1" else "1.2"
        if geometry != "raid1":
            ctx.sh("modprobe " + ("raid456" if geometry == "raid5" else "raid0"))
        args = "--bitmap=none --assume-clean " if geometry == "raid1" else "--chunk=64 "
        if geometry == "raid5":
            args += "--assume-clean --bitmap=none "
        drives = " ".join("/dev/" + m for m in members)
        ctx.sh(f"mdadm --create /dev/md0 --metadata={metadata} --level={geometry[-1]} "
               f"--raid-devices={len(members)} {args}--run {drives}")
        for m in members:
            text = ctx.sh(f"cat /sys/block/md0/md/dev-{m}/offset")
            offsets[m] = int(re.search(r"(?m)^(\d+)$", text)[1])
        ctx.sh(f"grep -qx {geometry} /sys/block/md0/md/level && "
               f"grep -qx {metadata} /sys/block/md0/md/metadata_version")
    ctx.sh(f"mkfs.ext4 -q -F /dev/{volume} && mount -t ext4 -o errors=remount-ro /dev/{volume} {MOUNT}")
    if geometry == "raid1":
        ctx.sh("md_uuid=$(mdadm --detail --export /dev/md0 | sed -n 's/^MD_UUID=//p') && "
               r"""fs_uuid=$(blkid /dev/md0 | sed -n 's/.* UUID="\([^"]*\)".*/\1/p') && """
               f"""mount_id=$(awk '$5=="{MOUNT}" {{print $1}}' /proc/self/mountinfo) && """
               "printf '%s %s %s %s %s\\n' "
               '"$(cat /sys/class/block/md0/diskseq)" "$(cat /sys/class/block/md0/dev)" '
               '"$md_uuid" "$fs_uuid" "$mount_id" >/run/revival-raid-write.owner')
    return volume, metadata, offsets


def stats(ctx, members):
    listing = ctx.sh("for d in " + " ".join(members) +
                     "; do awk -v d=$d '{print \"QKSTAT\",d,$3,$7}' /sys/block/$d/stat; done")
    rows = {m: dict(read_sectors=int(r), write_sectors=int(w)) for m, r, w in
            re.findall(r"(?m)^QKSTAT (\w+) (\d+) (\d+)$", listing)}
    require(set(rows) == set(members), "missing counters")
    return rows


def io(ctx, members, volume, storage):
    devices = members if volume == "sdb" else ["md0"] + members
    counters = storage["stats"]
    size = ctx.scenario["storage"]["direct_mib"]
    for name in ("buffered", "direct"):
        path = f"{MOUNT}/qk-{name}"
        expected = digest_for(ctx.scenario, name)
        ctx.sh(generate_command(ctx.scenario, name) + f" && sha256sum /run/qk.input | grep '^{expected}'")
        counters[name+"_before"] = stats(ctx, devices)
        flags = "oflag=direct" if name == "direct" else ""
        read_flags = "iflag=direct" if name == "direct" else ""
        with ctx.window(name):
            text = ctx.sh(f"dd if=/run/qk.input of={path} bs=64K count={size*16} {flags} conv=fsync && "
                          f"dd if={path} of=/run/read-back bs=64K {read_flags} && sha256sum /run/read-back")
        digest = re.search(r"(?m)^([a-f0-9]{64})  /run/read-back$", text)[1]
        require(digest == expected, "readback digest")
        storage[name+"_sha256"] = digest
        counters[name+"_after"] = stats(ctx, devices)
    for field in ("read_sectors", "write_sectors"):
        delta = sum(counters["direct_after"][m][field] - counters["direct_before"][m][field] for m in members)
        require(delta >= size*2048, "insufficient member activity for direct I/O")
    return devices


def release(ctx, volume):
    ctx.sh(f"sync && test \"$(cat /sys/fs/ext4/{volume}/errors_count)\" = 0 && umount {MOUNT}")
    if volume == "md0":
        ctx.sh("mdadm --stop /dev/md0")
    ctx.sh("sync && umount /var/lib/revival-state")
    ctx.guest.sendline("reboot -f")
    ctx.guest.expect(pexpect.EOF, timeout=25)
    ctx.guest.close()
    require(ctx.guest.exitstatus == 0, "unexpected QEMU termination")

def uptime(ctx):
    line = ctx.sh("cat /proc/uptime")
    sec, frac = re.search(r"(?m)^(\d+)\.(\d\d) ", line).groups()
    return int(sec)*100 + int(frac)


def check_array(ctx, identity, storage, devices, callback):
    # Same function slices as storage-maintenance/test-md-load-qemu.py,
    # extracted inside the guest from the installed maintenance program.
    setup = r"""
    scheduler=/usr/sbin/revival-storage-maintenance
    . /usr/lib/revival/storage-topology.sh
    sed -n '/^number() {/,/^job_name() {/p; /^array_writable() {/,/^disk_power() {/p; /^sysfs_ready() {/,/^md_command() {/p' "$scheduler" |
       sed '/^job_name() {/d; /^disk_power() {/d; /^md_command() {/d' >/run/qk-admission
    . /run/qk-admission
    proc=/proc sys=/sys runtime=/run array=/sys/block/md0 md=/sys/block/md0/md
    array_name=md0 array_mountpoint=/srv/revival/data
    disks="/sys/block/sdb /sys/block/sdc" job=raid-check admission=overdue level=raid1 shared_runtime=/run
    """.strip()
    FIX["put_text"](ctx.guest, "/run/qk-start", "set -eu\n" + setup + r"""
    quiet_load
    check_volume
    : >/run/observation
    mkfifo /run/control
    md_control start "$md" /run/observation /run/control
    grep -qx check "$md/sync_action"
    echo ADMITTED
    """)
    md = "/sys/block/md0/md"
    counters = storage["stats"]
    counters["check_before"] = stats(ctx, devices)
    identity["check_begin_cs"] = uptime(ctx)
    line = ctx.sh("sh /run/qk-start")
    require(re.search(r"(?m)^ADMITTED$", line), "maintenance admission")
    with ctx.window("after"):
        services = callback(ctx, "after")
    # Require progress strictly during the check and successful completion.
    line = ctx.sh(f"md={md}; while grep -qx check $md/sync_action; do "
                  "read p sep t <$md/sync_completed; "
                  "if test \"$sep\" = / && test \"$p\" -gt 0; then echo QKPOS $p $t; break; fi; "
                  "sleep .1; done")
    position = re.search(r"(?m)^QKPOS (\d+) (\d+)$", line)
    require(position, "no check progress observed after client")
    pos, total = map(int, position.groups())
    require(0 < pos <= total, "check extent")
    ctx.sh("while grep -qx check $md/sync_action; do sleep .25; done; "
           "while /usr/libexec/revival/storage-maintenance-md running /run/observation; do sleep .1; done; "
           "grep -qx idle $md/sync_action && grep -qx check $md/last_sync_action && "
           "grep -qx 0 $md/mismatch_cnt && grep -qx 0 $md/degraded", timeout=120)
    identity["check_end_cs"] = uptime(ctx)
    line = ctx.sh("if test -s /run/observation; then grep -qx 'passed 0' /run/observation && "
                  "echo PASSED; else echo UNVERIFIED; fi")
    observer = "passed" if re.search(r"(?m)^PASSED$", line) else "unverified"
    counters["check_after"] = stats(ctx, devices)
    storage["check"] = dict(requested=True, admission="overdue", start="check", position=pos,
                            total=total, end="idle", last="check", mismatch=0, degraded=0, observer=observer)
    return services


def acquire(paths, scenario, services):
    cfg = scenario["storage"]
    geometry = cfg["geometry"]
    require(type(cfg["probe"]) is bool and type(cfg["check"]) is bool, "boolean controls")
    require(not cfg["check"] or geometry == "raid1", "check requires raid1")
    for key, low, high in (("member_mib", 32, 1024), ("member_mib_s", 1, 256), ("direct_mib", 1, 8)):
        require(type(cfg[key]) is int and low <= cfg[key] <= high, key)
    root_key = "root_md" if geometry in ("raid0", "raid5") else "root"
    root = Path(paths[root_key])
    before = verify(paths, root_key)
    members = ["sdb", "sdc", "sdd"][:LEVELS[geometry]]
    with tempfile.TemporaryDirectory(prefix="qk-arm-", dir=os.getenv("QK_TMPDIR", "/tmp")) as name:
        work = Path(name)
        ctx = Console(guest=None, work=work, scenario=scenario, paths=paths,
                      port=RELEASE["free_local_port"](), windows={})
        disks = [Member(work, m, cfg) for m in members]
        try:
            with ctx.window("boot"):
                identity = prepare(ctx, root, disks)
            memory = [ctx.available()]
            identity.update(sha256=before, host_resolution_ns=max(1, round(1e9*time.get_clock_info("monotonic").resolution)))
            with ctx.window("provision"):
                volume, metadata, offsets = provision(ctx, geometry, members)
            storage = dict(geometry=geometry, members=members, metadata=metadata, offset_sectors=offsets,
                           check=dict(requested=False), stats={})
            devices = io(ctx, members, volume, storage)
            rows = []
            if cfg["check"]:
                with ctx.window("before"):
                    rows.extend(services(ctx, "before"))
                with ctx.window("check"):
                    rows.extend(check_array(ctx, identity, storage, devices, services))
            with ctx.window("done"):
                rows.extend(services(ctx, "done"))
            memory.append(ctx.available())
            with ctx.window("release"):
                release(ctx, volume)
            storage["released"] = True
        finally:
            if ctx.guest is not None and not ctx.guest.closed:
                ctx.guest.close(force=True)
            for disk in disks:
                disk.close()
            system = work / "test.raw"
            if system.exists():
                RELEASE["check_root"](root, system)
            require(before == verify(paths, root_key), "base image changed")
        errors = [e for disk in disks for e in disk.errors]
        require(not errors, errors)
        events = sorted((e for disk in disks for e in disk.events), key=lambda x:x["submit"])
        counts = {disk.name:disk.count for disk in disks if cfg["probe"]}
        require(sum(counts.values()) == len(events), "member capture incomplete")
        storage.update(counts=counts, losses=0, receipts=receipts(events))
        allocated = sum(f.stat().st_blocks * 512 for f in work.iterdir() if f.is_file())
        identity.update(inputs_unchanged=True, closed=True, phase_windows=ctx.windows,
                        mem_samples_kib=memory, fixture_bytes=allocated)
        if "network" in scenario:
            import net_guest
            identity["network"] = net_guest.finalize(ctx, rows)
        return dict(events=events, storage=storage, services=rows, guest=identity)


def faults(paths, scenario):
    """Three separate failures. Only a verified cleanup permits the next boot."""
    results = {}
    local = {**scenario, "storage": {**scenario["storage"], "geometry": "single", "check": False,
                                     "member_mib": 32, "member_mib_s": 64, "direct_mib": 1}}
    for fault, expected in (("device", RuntimeError), ("timeout", TimeoutError), ("interrupted", EOFError)):
        calls = []

        def fail(ctx, phase):
            calls.append(ctx)
            if fault == "device":
                ctx.sh("test -b /dev/sdz")
            elif fault == "timeout":
                ctx.sh("sleep 5", timeout=1)
            else:
                require(ctx.guest.terminate(force=True), "guest interruption failed")
                ctx.guest.expect(pexpect.EOF, timeout=3)
                raise EOFError("guest interrupted")
            raise AssertionError("fault not detected")

        try:
            acquire(paths, local, fail)
        except expected:
            require(len(calls) == 1 and calls[0].guest.closed and not calls[0].guest.isalive()
                    and not calls[0].work.exists(), "incomplete guest cleanup")
            results[fault] = dict(rejected=True, cleaned=True)
    return results
