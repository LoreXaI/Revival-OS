# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the pinned candidate using its own isolated thermal fixture."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from . import FLAGS, LIVE, REOPEN, proposed

PIN = "2d720e8f43df65148a85bc1719ab9c9977767f2a"
FILES = """test-storage-health.py revival-storage-health
storage-policy/storage-topology.sh storage-policy/storage-smart.sh
storage-policy/storage-smart-decode.awk storage-policy/storage-smart-history.awk
storage-policy/defaults.tsv storage-health-native/generate.py
storage-health-native/test-thermal.py storage-health-native/health.c
storage-protection/storage-protection.c storage-maintenance/revival-storage-maintenance
storage-layout/storage-raid-common.sh storage-layout/storage-raid-replace
storage-layout/storage-layout.c storage-layout/storage-raid-boot revival-raid-read-write""".split()
UI = "observer.js view-storage-recovery.js storage-smart.js settings.js".split()


def sources(repo, dest):
    result = {}
    for prefix, files in (("buildroot/full-system", FILES), ("ui/phase4", UI)):
        for name in files:
            path = prefix + "/" + name
            data = subprocess.check_output(["git", "-C", repo, "show", PIN+":"+path])
            result[path] = sha256(data).hexdigest()
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
    return result


def part(text, start, end):
    a = text.index(start)
    return text[a:text.index(end, a)]


def fixture(src, work):
    native = src / "storage-health-native"
    sys.path.insert(0, str(native))
    try:
        harness = native / "test-thermal.py"
        ns = dict(__file__=str(harness), __name__="native_fixture")
        code = harness.read_text().replace("token in source for token", "token in source.replace(str(work), 'FIXTURE') for token")
        exec(compile(code, str(harness), "exec"), ns)
        prepare = ns["prepare"]
    finally:
        sys.path.pop(0)
    fixture = src / "test-storage-health.py"
    text = fixture.read_text()
    # Keep upstream fake SMART, locks, commands, headers, mount and sampler.
    text = text[:text.index("    assert sample(1)")] + part(
        text, '    write(array / "diskseq", "20', '    if wakes:\n        wake_sequences')
    text = text.replace('    for deployed, fixture in (', '    replacements = (').replace(
        '    ):\n        assert deployed in source',
        '    )\n    for deployed, fixture in replacements:\n        assert deployed in source')
    text = text.replace('[busybox, "sh", script, action],',
                         '([work / "native", action] if action == "thermal" else [busybox, "sh", script, action]),')
    text += '    prepare(work, replacements, busybox)\n    return array, sample, members\n'
    scope = dict(__file__=str(fixture), __name__="fixture", prepare=prepare)
    exec(compile(text, str(fixture), "exec"), scope)
    array, sample, members = scope["exercise"](work, shutil.which("busybox"))
    compat = work / "bin/health-compat.sh"
    line = 'if [ "$1" = full ]; then'
    assert compat.read_text().count(line) == 1
    compat.write_text(compat.read_text().replace(line, line+'\n    : > "$W/full"'))
    def attr(path, value):
        scope["write"](path, str(value)+"\n")
    controller = work / "sys/devices/mock"
    attr(controller/"vendor", "0x11ab")
    attr(controller/"device", "0x7042")
    driver = work / "sys/bus/pci/drivers/sata_mv"
    driver.mkdir(parents=True)
    (controller/"driver").symlink_to(driver)
    attr(work/"interval", 30)
    for n, disk in enumerate(members):
        node = disk.name+"3"
        rd = array / f"md/rd{n}"
        (array/"md"/("dev-"+node)).symlink_to(rd)
        (work/"sys/class/block"/node).symlink_to(disk/node)
        attr(array/"slaves"/node, "")
        attr(rd/"slot", n)
        attr(rd/"offset", 0)
        attr(rd/"errors", 0)
        attr(disk/"queue/logical_block_size", 512)
    for name, value in (("reshape_position", "none"), ("resync_start", "none"),
                        ("array_state", "clean"), ("mismatch_cnt", 0)):
        attr(array/"md"/name, value)
    return array, sample


def protection(src):
    code = (src / "storage-protection/storage-protection.c").read_text()
    pieces = [
        part(code, "#define _GNU_SOURCE", "static FILE *open_input").replace("#include <jansson.h>", ""),
        part(code, "static FILE *open_input", "static bool disk_name"),
        part(code, "static int nominal_tolerance", "static struct array *find_array"),
        """int main(int argc,char **argv){
        fixture=argv[1]; array_observations();
        if (argc!=2 || arrays_count!=1) return 1;
        struct array *a=&arrays[0];
        printf("%d %d", a->missing,a->remaining);
        return 0;}"""]
    cmd = src / "protection"
    subprocess.run(["cc", "-std=c11", "-x", "c", "-", "-o", cmd],
                   input="\n".join(pieces), text=True, check=True)
    return cmd


def guards(src, work, feature):
    maintenance = (src / "storage-maintenance/revival-storage-maintenance").read_text()
    layout = src / "storage-layout"
    code = "\n".join((
        'set -eu; sys=$1/sys; proc=$1/proc; run=$1/run; dev=$1/dev; volume=primary; target=',
        (work / "topology").read_text(),
        part(maintenance, "number() {", "job_name() {"),
        part(maintenance, "volume_identity() {", "disk_node_matches() {"),
        'disk_node_matches() { test -f "$dev/${1##*/}"; }',
        part(maintenance, "\ntopology() {", "same_topology() {"),
        "if topology; then echo yes; else echo no; fi",
        part((layout/"storage-raid-common.sh").read_text(), "examine_member() {", "unused_device() {"),
        part((layout/"storage-raid-replace").read_text(), "verify_active_members() {", "build_intent() {"),
        """md=$array; blocks=$sys/class/block; wanted=abc; version=1.0; level=raid1; expected_count=2
missing_role=0; replacement_identity=B; component_size=130944
registered_nodes='sdb3 8:19 10 131072 B
sdc3 8:35 11 131072 C'
mdadm() {
 case "$2" in
 sdb3) f=$feature; r=0; u=aaaaaaaa ;;
 sdc3) f=0x0; r=1; u=bbbbbbbb ;;
 *) return 1 ;;
 esac
 suffix=
 if [ "$f" = 0x8 ]; then suffix=" - bad blocks present."; fi
 cat <<EOF
Version : 1.0
Feature Map : $f
Array UUID : abc
Raid Level : raid1
Raid Devices : 2
Used Dev Size : 130944 sectors
State : clean
Device UUID : $u:11111111:22222222:33333333
Bad Block Log : 512 entries available at offset -8 sectors$suffix
Checksum : 0abc - correct
Events : 39
Device Role : Active device $r
Array State : AA
EOF
}
feature=$2
write_metadata() {
    metadata=$(mdadm --examine sdb3)
    role=0 uuid=abc expected_features=0x0
""" + part((src/"revival-raid-read-write").read_text(),
           r"""    printf '%s\n' "$metadata" | awk -F ' : ' -v uuid="$uuid" -v role="$role" -v features=""",
           "\n}\n") + """
}
if write_metadata >/dev/null; then echo yes; else echo no; fi
if verify_active_members complete; then echo yes; else echo no; fi
if mdadm --examine sdb3 | examine_member boot >/dev/null; then echo yes; else echo no; fi
if mdadm --examine sdb3 | examine_member cold >/dev/null; then echo yes; else echo no; fi"""))
    flags = subprocess.check_output(["busybox", "sh", "-c", code, "test", work, feature],
                                    text=True).split()
    if len(flags) != 5 or set(flags) - {"yes", "no"}:
        raise ValueError(flags)
    keys = ("maintenance_topology", "rw_metadata", "verify_active_members_complete", "boot_metadata", "cold_metadata")
    return dict(zip(keys, [v == "yes" for v in flags]))


def dashboard(src, raid, state, readonly):
    observer = (src/"observer.js").read_text()
    settings = (src/"settings.js").read_text()
    smart = (src/"storage-smart.js").read_text()
    bay = (src/"view-storage-recovery.js").read_text()
    code = "\n".join((
        part(observer, "const storageStates =", "const alertMessages ="),
        part(observer, "const raidActions =", "const arrayHealth ="),
        part(observer, "function raidSummary(", "const bayDevice ="),
        part(settings, "const memberStates =", "const deviceLabel ="),
        """const [raid,state,readonly] = JSON.parse(process.argv[1]);
const data={storage_health:{schema:1,raid},mounts:[{name:"/srv/revival/data",readonly}]};
const health=data.storage_health, member={state}, row=member;
const disks=[{health:"good",freshness:"fresh"},{health:"good",freshness:"fresh"}];
const storageAge=()=>0, storageMaxAge=330, finite=Number.isFinite, elapsedText=()=>"", noData="";
const smartLabel=x=>x, activeStorageAlert=()=>false;
const status={}, document={querySelector:()=>status};
raidSummary(data);""",
        part(settings, "const reported = typeof member.state", "const slot = Number.isInteger(member.slot)"),
        part(bay, "const states = smartLabel(row?.state)", "return part ?"),
        part(smart, "const mounts = Array.isArray(data.mounts) ? data.mounts.filter", "document.querySelector(\"#storage-alert\").dataset.health"),
        "console.log(JSON.stringify({summary:status.textContent,grade,bay:role,detail:description}));"))
    return json.loads(subprocess.check_output(
        ["node", "-e", code, json.dumps([raid, state, readonly])], text=True))


def replay(repo, scratch):
    src = scratch / "src"
    hashes = sources(repo, src)
    work = scratch / "fixture"
    array, sample = fixture(src, work)
    evaluator = protection(src)
    cases = {}
    clean = ("in_sync", "", "")
    for n, (key, member) in enumerate((
        ("control", clean), ("latent", (FLAGS, LIVE, "")), ("reopened_ro", ("in_sync", REOPEN, "")),
        ("reopened_rw", ("in_sync", REOPEN, "")), ("restored", clean))):
        readonly = key == "reopened_ro"
        mode = "ro" if readonly else "rw"
        (array/"md/array_state").write_text("readonly\n" if readonly else "clean\n")
        (work/"proc/self/mountinfo").write_text(f"44 2 9:7 / /srv/revival/data {mode} - ext4 /dev/md7 {mode}\n")
        for role, (flags, bad, pending) in enumerate((member, clean)):
            rd = array / f"md/rd{role}"
            (rd/"state").write_text(flags+"\n")
            (rd/"bad_blocks").write_text(bad)
            (rd/"unacknowledged_bad_blocks").write_text(pending)
        marker = work/"full"
        marker.unlink(missing_ok=True)
        thermal = sample(50+n*60, "thermal")
        shell = sample(51+n*60)
        missing, remaining = map(int, subprocess.check_output([evaluator, work]).split())
        decisions = guards(src, work, "0x8" if member[1] else "0x0")
        cases[key] = dict(state=member[0], bad_rows=len(member[1].splitlines()),
                          fallback_full=marker.exists(), thermal=thermal["raid"], shell=shell["raid"],
                          thermal_disks=[d["name"] for d in thermal["disks"]],
                          protection=dict(missing=missing, tolerance_remaining=remaining),
                          dashboard=dashboard(src, shell["raid"], member[0], readonly),
                          checks=decisions, proposed=proposed(member, clean))
    return dict(schema="diag-v3-health-1", candidate=PIN, observations=cases, sources=hashes,
                synthetic=True, units="MD sectors of 512 B, half-open intervals",
                g11_console="ff5bcff42dcc221f6773eae5357382539b8f347257832a12b5a15183880b5606",
                g13_console1="7f3fbd308fdb04530dec46904a342e5361f4cfe2770f54ff69e89ee06f8bc65c",
                g13_console2="b82b2defa7db4daaad490c825fc65f3229238124918927784428e86966b4b95a")


def run(repo):
    if not __debug__:
        raise RuntimeError("fixture requires asserts")
    with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp:
        previous = os.environ.get("TMPDIR")
        os.environ["TMPDIR"] = tmp
        try:
            return replay(repo, Path(tmp))
        finally:
            if previous is None:
                del os.environ["TMPDIR"]
            else:
                os.environ["TMPDIR"] = previous


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("candidate", type=Path)
    cli.add_argument("--verify", type=Path)
    args = cli.parse_args()
    output = json.dumps(run(args.candidate), indent=2, sort_keys=True, ensure_ascii=False)+"\n"
    if args.verify:
        if args.verify.read_bytes() != output.encode():
            raise SystemExit("health projection mismatch")
        print("PASS health replay")
    else:
        print(output, end="")
