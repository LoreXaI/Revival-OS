# SPDX-License-Identifier: GPL-3.0-or-later
"""Dedicated contention and stop tests using the same QK-01 payloads."""
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from sync_trial import ARMS, HERE, HEALTH, compose, read, sub, digest


def launch(work, arm):
    idle = Path(os.environ["Q"])/"eth06/observer/idle"
    folder = work/("fault-input-"+arm)
    compose(folder, work/("both" if arm=="opt" else "ref"), "near", arm)
    image = folder/"base.ext4"
    init = read(image, "/qk-init").decode().split("insmod /qk.ko\n")[0]
    init += (HERE/"collision.sh").read_text()
    step = 'mv -f "$thermal_staging" "$runtime/thermal"'
    health = sub(read(image, HEALTH).decode(), step,
                 '[ ! -e /run/qk-interrupt ] || exit 1\n'+step)
    pins = {}
    for path, data in [("/qk-init",init), (HEALTH,health)]:
        src = Path(path).name+".fault"
        (folder/src).write_text(data)
        sp.run(["sh","-n",src], cwd=folder,check=True)
        sp.run(["debugfs","-w","-f","-",image], cwd=folder, check=True, text=True,
               input=f"rm {path}\nwrite {src} {path}\nset_inode_field {path} mode 0100755\n")
        if read(image,path)!=data.encode():
            raise ValueError(path)
        pins[path]=digest(data.encode())
    (folder/"fault.json").write_text(json.dumps(pins, sort_keys=True))
    sp.run(["e2fsck","-fn",image],check=True)
    sp.run(["bash", idle/"launch.sh",folder,work/("fault-"+arm),"3","60","36000","3"],check=True)
    (folder/"base.ext4").unlink()


def collect(work):
    return {a:(work/("fault-"+a)/"events").read_text().splitlines() for a in ARMS}


if __name__=="__main__":
    os.umask(0o077)
    work=Path(sys.argv[1]).resolve()
    for arm in ARMS:
        launch(work,arm)
    print(json.dumps(collect(work),sort_keys=True,indent=2))
