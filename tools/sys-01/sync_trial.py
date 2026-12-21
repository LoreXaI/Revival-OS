# SPDX-License-Identifier: GPL-3.0-or-later
"""SYS-01. Isolated guest overlays only. Never install on a running system."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
import shutil
import subprocess as sp
import sys

from trial import digest, read

HERE = Path(__file__).resolve().parent
HEALTH = "/usr/sbin/revival-storage-health"
SENSORS = "/usr/libexec/revival/thermal/fan-sensors.sh"
EVENTS = "/usr/sbin/revival-storage-events"
# All arms have the same diagnostic instrumentation and lock classifier.
# Only opt has the two cost changes. Retry and central use the stock loops.
ARMS = ("ref", "opt", "retry", "central")
PROFILES = {"standby": (30, False), "near": (28, True), "offset": (45, True)}
CASES = {p+"-"+a: (p, a) for p in PROFILES for a in ARMS}
TRACE = r"""
trace() {
    local tick rest
    read -r tick rest </proc/uptime
    printf 'QKS %s %s %s %s\n' "$tick" "$$" "$request" "$*" >>/run/qks
}
"""
COMMIT = r"""
trace published "$uptime"
if [ "$policy_arm" = central ]; then
    printf '%s %s %s%s\n' "$uptime" "$$" "$action" "$claims" >"$runtime/generation.$$"
    mv -f "$runtime/generation.$$" "$runtime/generation"
    trace commit "$uptime"
    for pid in $claims; do
        rm -f "$runtime/request.thermal.$pid" "$runtime/request.sample.$pid"
    done
fi
"""


def sub(text, old, new):
    if text.count(old) != 1:
        raise ValueError(old)
    return text.replace(old, new)


def instrument(text, arm):
    if digest(text.encode()) != "333a05ce860a708a4bd356a1cfa37603a4183e38e2b55f35f6883f5e344916b9":
        raise ValueError("unexpected health")
    begin = text.index("flock -n 8 || exit 0")
    end = text.index("read -r uptime rest", begin)
    # The guest calls only sample and thermal, never stop/start in this matrix.
    # Preserve native start separately. No commands run under the fan lock.
    policy = "base" if arm in ("ref", "opt") else arm
    text = (text[:begin] + TRACE + 'request=$action\ntrace begin\npolicy_arm='+policy+
            '\nif [ "$action" = start ]; then\n'+text[begin:end]+'else\n'+
            (HERE/"dispatch.sh").read_text()+'\nfi\n'+text[end:])
    text = sub(text, 'trap \'rm -f "$staging"', 'trap \'[ -z "${offer:-}" ] || rm -f "$offer"; rm -f "$staging"')
    for kind, args in (("power", '"$dev/$name"'), ("smart", '-H -A -l error -l selftest "$dev/$name"')):
        old = 'output=$(storage_smart '+args+' 2>&1) || status=$?'
        text = sub(text, old, old+'\n                trace '+kind+' "$role" "$status"')
    text = sub(text, '    fan_temp=$temperature',
               '    trace disk "$role" "$power" "$sample_json" "$refresh"\n    fan_temp=$temperature')
    text = sub(text, 'mv -f "$staging" "$runtime/status.json"',
               'if [ "$policy_arm" = central ]; then rm -f "$runtime/generation"; fi\nmv -f "$staging" "$runtime/status.json"')
    text = sub(text, 'exec 8>&- 9>&-', COMMIT+'exec 8>&- 9>&-')
    text = sub(text, 'evaluate >/dev/null 2>&1 || :',
               'evaluate >/dev/null 2>&1 && trace evaluated 0 || trace evaluated "$?"')
    return text+"trace end\n"


def compose(folder, base, profile, arm):
    folder.mkdir()
    image = folder/"base.ext4"
    shutil.copyfile(base/"base.ext4", image)
    second, active = PROFILES[profile]
    def source(name):
        return read(image, name).decode()
    sensor = sub(source(SENSORS), '    case "$stamp" in',
                 """    printf 'QKF %s %s %s %s %s %s\\n' "$now" "$stamp" "$power0" "$stamp0" "$power1" "$stamp1" >>/run/qks
    case "$stamp" in""")
    thermal = "/usr/libexec/revival/thermal/thermal-checkpoint.sh"
    thermal_script = sub(source(thermal),'if ! fan_cached_pair "$now"; then hdd0= hdd1=; fi',
        """if fan_cached_pair "$now"; then
                printf 'QKR %s ok\\n' "$now" >>/run/qks
            else
                printf 'QKR %s fallback\\n' "$now" >>/run/qks
                hdd0= hdd1=
            fi""")
    events = sub(source(EVENTS), 'flock -n 9 || exit 0',
        TRACE+'request=events\nflock -n 9 || { trace missed; exit 0; }\ntrace acquired')
    edits = {HEALTH: instrument(source(HEALTH), arm), SENSORS: sensor, thermal: thermal_script,
             EVENTS: events, "/qk-init": sub(source("/qk-init"), "00:04:30", f"00:04:{second}"),
             "/qk-end": sub(source("/qk-end"), 'cat /run/markers\nfor', 'cat /run/markers\ncat /run/qks\nfor')}
    if active:
        edits["/usr/sbin/smartctl"] = (HERE/"smart-fixture.sh").read_text()
    commands = []
    for path, body in edits.items():
        name = Path(path).name
        (folder/name).write_text(body)
        sp.run(["sh", "-n", name], cwd=folder, check=True)
        mode = "644" if path == SENSORS else "755"
        commands.extend([f"rm {path}", f"write {name} {path}", f"set_inode_field {path} mode 0100{mode}"])
    commands += ["write ../qk-lock /qk-lock", "set_inode_field /qk-lock mode 0100755"]
    sp.run(["debugfs", "-w", "-f", "-", image], cwd=folder,
           input="\n".join(commands)+"\n", text=True, check=True)
    sp.run(["e2fsck", "-fn", image], check=True)
    hashes = {path:digest(body.encode()) for path, body in edits.items()}
    hashes["/qk-lock"] = digest((folder.parent/"qk-lock").read_bytes())
    for path, expected in hashes.items():
        if digest(read(image, path)) != expected:
            raise ValueError(path)
    (folder/"pins.json").write_text(json.dumps(hashes, sort_keys=True, indent=2)+"\n")


def main():
    import trial
    os.umask(0o077)
    work = Path(sys.argv[1]).resolve()
    idle = Path(os.environ["Q"])/"eth06/observer/idle"
    trial.prepare(work, idle)
    sp.run([os.environ["CC"], "-static", "-Os", "-s", "-Wall", "-Wextra", "-Werror",
            HERE/"lock-probe.c", "-o", work/"qk-lock"], check=True)

    def launch(label):
        profile, arm = CASES[label]
        dest = work/("input-"+label)
        compose(dest, work/("both" if arm=="opt" else "ref"), profile, arm)
        sp.run(["bash", idle/"launch.sh", dest, work/label, "2047", "300", "36000", "3"], check=True)
        print(label, "closed", flush=True)
        (dest/"base.ext4").unlink()
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(launch, CASES))


if __name__ == "__main__":
    main()
