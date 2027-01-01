#!/bin/bash
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
export G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
export TMPDIR="$U"
[[ $U == /dev/shm/* && -f $U/observe/native && ! -e $U/STOP ]]
kernel=observe; if [[ ${4:-} == long ]]; then kernel=long_observe; fi
python3 -B "$here/prepare.py" "$K/tools/kirkwood-sim" "$U/$kernel" "$1"
cd "$1"
python3 -B - "$2" "$3" <<'PY'
from pathlib import Path
import sys
mem,workers=map(int,sys.argv[1:])
assert mem in (128,256) and workers in (1,2,8)
p=Path('guest.py')
s=p.read_text()
s=s.replace('import launch as l',f'''import launch as l
saved=l.exact
def ram(binary, opts, **kwargs):
    assert opts[opts.index('-nic')+1]=='none'
    opts[opts.index('-m')+1]='{mem}'
    return saved(binary,opts,**kwargs)
l.exact=ram''')
p.write_text(s)
p=Path('services.sh')
s=p.read_text().replace(' -t -U 2',' -t -U '+str(workers)).replace('threads")" = 2','threads")" = '+str(workers))
s=s.replace('/mnt/probe nfs','''grep MemTotal /proc/meminfo
cat /sys/block/md0/size
echo 1 >/proc/trial_obs
/mnt/probe nfs
echo 0 >/proc/trial_obs
cat /proc/trial_obs''')
p.write_text(s)
PY
if [[ ${4:-} == long ]]; then python3 -B "$here/long.py" "$PWD"; fi
test ! -e "$U/STOP"
python3 -B guest.py run:d16:up:write >log 2>&1 || { tail -n 8 log; tail -n 5 run/console; exit 1; }
tr -d '\r' < run/console > console.lf
grep -x 'PASS-RA-UNIFIED' console.lf
grep -E '^(MemTotal|RA mode=3 .* (grant=[1-9][0-9]*) first=[1-9]|FINISH )' console.lf|head -6
