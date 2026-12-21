# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline QK-01 factorial on a fixed functional storage base, synthetic media only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess as sp
import trial
from sync_trial import HEALTH, SENSORS, TRACE, sub, HERE

PROFILES = {"near": (28, True), "offset": (45, True), "standby": (30, False)}
FILES = {
    "/usr/sbin/revival-storage-health":"revival-storage-health",
    "/usr/sbin/revival-orderly-power":"revival-orderly-power",
    "/usr/sbin/revival-supervise":"revival-supervise",
    "/usr/sbin/revival-storage-events":"storage-events/revival-storage-events",
    "/usr/libexec/revival/storage-raid-boot":"storage-layout/storage-raid-boot",
    "/usr/libexec/revival/config/adapters/storage-protection":"storage-protection/protection-config",
    "/usr/libexec/revival/storage-protection-actions":"storage-protection/storage-protection-actions",
    "/usr/lib/revival/storage-protection.sh":"storage-protection/storage-protection.sh",
}
EVALUATOR = "/usr/libexec/revival/storage-protection"
CHECKPOINT = "/usr/libexec/revival/thermal/thermal-checkpoint.sh"


def instrument(text):
    # All annotations are shell builtins. Keep the final exec and its exit
    # status intact. Receipts are read at the end, not by another poller.
    text = sub(text, 'REVIVAL_LOCK_ROLE=health-$action "$evaluator" try-lock 8',
               TRACE+'request=$action\ntrace begin\n'+
               'REVIVAL_LOCK_ROLE=health-$action "$evaluator" try-lock 8 || '
               '{ code=$?; trace lock8 "$code"; exit "$code"; }')
    text = sub(text, 'REVIVAL_LOCK_ROLE=health-$action "$evaluator" try-lock 9',
               'REVIVAL_LOCK_ROLE=health-$action "$evaluator" try-lock 9 || '
               '{ code=$?; trace lock9 "$code"; exit "$code"; }\ntrace admitted')
    for kind, args in (("power", '"$dev/$name"'), ("smart", '-H -A -l error -l selftest "$dev/$name"')):
        old = 'output=$(storage_smart '+args+' 2>&1) || status=$?'
        text = sub(text, old, old+'\n                trace '+kind+' "$role" "$status"')
    text = sub(text, '    fan_temp=$temperature',
               '    trace disk "$role" "$power" "$sample_json" "$refresh"\n    fan_temp=$temperature')
    return sub(text, 'exec "$evaluator" submit', 'trace submit "$uptime"\nexec "$evaluator" submit')


def compose(folder, base, profile, source, evaluator):
    folder.mkdir()
    image = folder/"base.ext4"
    shutil.copyfile(base/"base.ext4", image)
    second, active = PROFILES[profile]
    def get(path):
        return trial.read(image, path).decode()
    files = {path:(source/name).read_bytes() for path,name in FILES.items()}
    files[EVALUATOR] = evaluator.read_bytes()
    files[HEALTH] = instrument(files[HEALTH].decode()).encode()
    files[SENSORS] = sub(get(SENSORS), '    case "$stamp" in',
        """    printf 'QKF %s %s %s %s %s %s\\n' "$now" "$stamp" "$power0" "$stamp0" "$power1" "$stamp1" >>/run/qks
    case "$stamp" in""").encode()
    files[CHECKPOINT] = sub(get(CHECKPOINT),'if ! fan_cached_pair "$now"; then hdd0= hdd1=; fi',
        """if fan_cached_pair "$now"; then
                printf 'QKR %s ok\\n' "$now" >>/run/qks
            else
                printf 'QKR %s fallback\\n' "$now" >>/run/qks
                hdd0= hdd1=
            fi""").encode()
    files["/qk-init"] = sub(get("/qk-init"), "00:04:30", f"00:04:{second}").encode()
    files["/qk-end"] = sub(get("/qk-end"), 'cat /run/markers\nfor', '''cat /run/markers
cat /run/qks
cd /run/revival-storage-protection
printf 'QKH '
cat history
echo
for kind in pending overflow last-skip; do
    if [ -e "$kind" ]; then echo "QKE $kind"; fi
done
cd /
for''').encode()
    if active:
        files["/usr/sbin/smartctl"] = (HERE/"smart-fixture.sh").read_bytes()
    cmds = []
    for i,(path,data) in enumerate(files.items()):
        if not trial.read(image,path):
            raise ValueError(path)
        (folder/f"src{i}").write_bytes(data)
        mode = "644" if path in (SENSORS, "/usr/lib/revival/storage-protection.sh") else "755"
        cmds += ["rm "+path, f"write src{i} {path}", f"set_inode_field {path} mode 0100{mode}"]
    sp.run(["debugfs","-w","-f","-",image], cwd=folder, input="\n".join(cmds)+"\n",
           text=True, check=True)
    sp.run(["e2fsck","-fn",image],check=True)
    for path,data in files.items():
        if trial.read(image,path)!=data:
            raise ValueError(path)
    (folder/"pins.json").write_text(json.dumps({k:trial.digest(v) for k,v in files.items()},
                                              indent=2,sort_keys=True)+"\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("functional",type=Path)
    parser.add_argument("evaluator",type=Path)
    parser.add_argument("--profiles",choices=PROFILES,nargs="+",default=list(PROFILES))
    parser.add_argument("--arms",choices=trial.ARMS,nargs="+",default=list(trial.ARMS))
    args = parser.parse_args()
    work = args.work.resolve()
    idle = Path(os.environ["Q"])/"eth06/observer/idle"
    source = args.functional.resolve()/"buildroot/full-system"
    for name in FILES.values():
        raw = sp.check_output(["git","-C",args.functional,"show",
                              "e08fad155df79cfed2047ac12942c120c614b9e2:buildroot/full-system/"+name])
        if (source/name).read_bytes()!=raw:
            raise ValueError(name)
    trial.prepare(work, idle)
    def launch(case):
        profile,arm = case
        label = profile+"-"+arm
        folder = work/("input-"+label)
        compose(folder, work/arm, profile, source, args.evaluator)
        sp.run(["bash",idle/"launch.sh",folder,work/label,"2047","300","36000","3"],check=True)
        print(label,"closed",flush=True)
        (folder/"base.ext4").unlink()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(launch, ((p,a) for p in args.profiles for a in args.arms)))


if __name__=="__main__":
    os.umask(0o077)
    main()
