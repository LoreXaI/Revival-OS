# SPDX-License-Identifier: GPL-3.0-or-later
"""Overlay only on an isolated QK-01 input composed by integrated.py."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import trial
from sync_trial import sub, HEALTH, HERE


def overlay(base, dest, files):
    dest.mkdir()
    image = dest/'base.ext4'
    shutil.copyfile(base/'base.ext4', image)
    cmds = []
    for i, (name, data) in enumerate(files.items()):
        (dest/f'file{i}').write_bytes(data)
        if trial.read(image, name):
            cmds.append('rm '+name)
        cmds += [f'write file{i} {name}', f'set_inode_field {name} mode 0100755']
    sp.run(['debugfs','-w','-f','-',image], input='\n'.join(cmds)+'\n', text=True, cwd=dest, check=True)
    sp.run(['e2fsck','-fn',image], check=True)
    for name,data in files.items():
        if trial.read(image,name) != data:
            raise ValueError(name)
    import json
    pins = json.loads((base/'pins.json').read_text())
    pins.update({name:trial.digest(data) for name,data in files.items()})
    (dest/'pins.json').write_text(json.dumps(pins, sort_keys=True, indent=2)+'\n')


def compose(base, dest, limit, transition=False):
    image = base/'base.ext4'
    init = trial.read(image,'/qk-init').decode()
    script = trial.read(image,HEALTH).decode()
    files = {}
    if limit not in (0,15,35):
        raise ValueError(limit)
    if limit:
        check = (HERE/'standby-reuse.sh').read_text()+f"""
if qk_standby_reuse {limit}; then
    [ ! -e "$runtime/stopping" ] || exit 76
    trace reuse "$qk_probe"
    exit 0
fi
"""
        script = sub(script, '# Read CPU consumed', check+'\n# Read CPU consumed')
        files[HEALTH] = script.encode()
    init = sub(init,'insmod /qk.ko','echo qk-idle-v1 >/run/qk-standby-contract\ninsmod /qk.ko')
    if transition:
        init = init.split('insmod /qk.ko')[0]+(HERE/'standby-check.sh').read_text()
        if transition == "deadline":
            init = init.split("if [ -e /run/test-two-wakes ]; then")[0]+(HERE/"standby-timeout.sh").read_text()
        if transition == "both":
            init = sub(init,"echo qk-idle-v1",": >/run/test-two-wakes\necho qk-idle-v1")
        smart = (HERE/'smart-fixture.sh').read_text()
        files['/usr/sbin/smartctl'] = sub(smart,'if [ "$#" = 1 ]; then','''if [ ! -f "/run/awake-${disk##*/}" ]; then
    echo 'Device is in STANDBY mode, exit(90)'
    exit 90
fi
if [ "$#" = 1 ]; then''').encode()
    files['/qk-init'] = init.encode()
    overlay(base, dest, files)


if __name__ == '__main__':
    compose(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), int(sys.argv[3]), sys.argv[4] if len(sys.argv)>4 else False)
