#!/usr/bin/env python3
"""Build the two locked shell paths from the canonical storage sampler."""
import argparse
from hashlib import sha256
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1]


def verify(data, expected, name):
    if sha256(data).hexdigest() != expected:
        raise ValueError(f"{name} changed, review the thermal sampler and its handoffs")


def generate(destination):
    code = (SOURCE / "revival-storage-health").read_text()
    verify(code.encode(), "6c8394f99a32db1fc73de22b12eb38855e2fa1e0829f46251481903d8750b36b",
           "revival-storage-health")
    verify((SOURCE / "storage-policy/defaults.tsv").read_bytes(),
           "40eec1bcc983f9b73ccb93867456a15773c87bdc0fbd763190872af83e3f72a4", "defaults.tsv")

    verify((SOURCE / "storage-policy/storage-settings.sh").read_bytes(),
           "81d2448492383ea03b14347b3a2db9e93502655331a26664b2b7b65669ae6e47", "storage-settings.sh")
    verify((SOURCE / "revival-state").read_bytes(),
           "32f9f7ab30cd39b1dc9253fd9b2ae63245346fc066a6342466877d679927c57c", "revival-state")

    def section(start, end):
        first = code.index(start)
        return code[first:code.index(end, first)]

    header = code[:code.index('case "$#')] + '''[ "$(id -u)" = 0 ] || exit 1
[ /proc/$$/fd/8 -ef "$runtime/sample.lock" ] &&
    [ /proc/$$/fd/9 -ef "$run/revival-raid-startup.lock" ] || exit 1
'''
    notices = section('notice()', 'raid_state=absent')
    policy = header + '''
smart_minutes=30
if [ -e "$storage_policy" ] || [ -L "$storage_policy" ]; then
    load_storage_settings || smart_minutes=30
fi
timer_code= timer_policy=default
''' + notices + section('load_timer()', 'apply_timer()') + '''
load_timer
printf '%s %s\n' "$smart_minutes" "$timer_policy"
'''

    # The C sampler already checked power mode. Preserve the counter snapshot
    # from that check and verify the physical disk sequence again independently.
    disk = section('load_confirmation()', 'primary_maintenance=no')
    first = disk.index('    stats=$(awk')
    last = disk.index('    if [ -r "$current" ]', first)
    disk = disk[:first] + '''    # Reuse the kernel counter snapshot that determined the guarded probe.
    # Completed IO after this observation belongs to the next sample.
    stats=$expected_stats
''' + disk[last:]
    first = disk.index('    case "$pm" in')
    last = disk.index('    case "$power" in', first)
    disk = disk[:first] + '''    [ "$sequence" = "$expected_seq" ] && [ "$stats" != "" ] &&
        [ "$(read_attribute "$disk/diskseq")" = "$sequence" ] || exit 1
    power=$observed
    if [ "$probed" = yes ]; then
        power_probes=$((power_probes + 1))
        probe_at=$uptime
    fi
''' + disk[last:]

    # Unsupported topology transfers the whole invocation before any probes.
    # The single-disk path instead receives the previously observed power mode.
    compat = header + '''
action=thermal
evaluator=/usr/libexec/revival/storage-protection
if [ "$1" = full ]; then
''' + code[code.index('read -r uptime'):] + '\nfi\n' + '''
[ "$1" = disk ] || exit 2
shift
role=$1 disk=$2 expected_seq=$3 expected_stats=$4 observed=$5 probed=$6
uptime=$7 smart_minutes=$8 timer_policy=$9
shift 9
timer_code=$1 array=$2 array_name=$3 raid_io_at=$4 raid_quiet=$5
thermal_staging=$6 protection_staging=$7 identity=$8
shift 8
raid_state=healthy primary_maintenance=no reserved_disks= failed_identities=
separator=
cpu_started=yes cpu_ticks=0 smart_cpu=0 power_cpu=0
disk_identity() { printf '%s' "$identity_arg"; }
identity_arg=$identity
''' + section('storage_cpu_ticks()', 'cpu_ticks=0\ncpu_started') + notices + section(
        'apply_timer()', 'raid_activity()') + disk + '''
sample_disk "$role" "$disk"
printf '\n%s\n' "$smart_cpu"
'''
    for name, body, digest in (
        ("health-policy.sh", policy, "78b5040a3b10ca9ae5bc125bedbfac4151693a5b0a807d11db35e36edf1860b3"),
        ("health-compat.sh", compat, "527a7a1e4a0784b1f8fe6a16951cf8ce12d19e176a45c0430f3dbd8fd9367630"),
    ):
        verify(body.encode(), digest, name)
        (destination / name).write_text(body)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    generate(parser.parse_args().destination)
