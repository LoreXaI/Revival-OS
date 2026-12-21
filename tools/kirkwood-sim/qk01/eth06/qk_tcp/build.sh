#!/bin/sh
# From qk01. LAB and CC identify the existing QK-01 inputs and ARM compiler.
set -eu
umask 077
: "${LAB:?set LAB}" "${CC:?set CC}"
T=${1:?new private staging directory}
export T LAB
mkdir "$T"
mkdir -p "$T/root/dev" "$T/root/proc" "$T/root/sys"
python3 -B - <<'PY'
import os, guest, inputs, json
from pathlib import Path
paths = {k:Path(os.environ['LAB'])/v for k,v in inputs.LAB.items()}
pins = json.loads(Path('inputs.json').read_text())['sha256']
for k in ('qemu','system_arm','kconfig','kernel','dtc','dtb'):
    if inputs.sha(paths[k]) != pins[k]:
        raise ValueError(k)
guest.seed_dtb(paths, Path(os.environ['T'])/'seed.dtb')
PY
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -static -s eth06/qk_tcp/endpoint.c -o "$T/root/init"
chmod 755 "$T/root/init"
mkfs.ext4 -q -F -d "$T/root" -E root_owner=0:0 "$T/disk.ext4" 8192
sha256sum "$T/root/init"
