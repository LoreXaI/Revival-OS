#!/bin/bash
# New scratch only. No TAP or NAS. R main, K simulator checkout, U private guest build.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
export G="$R/out/worktrees/raid1-opt-02/tools/raid1-opt-02/guest"
export TMPDIR="$U"
[[ $U == /dev/shm/* && -f $U/guest/native && ! -e $U/STOP ]]
python3 -B "$here/prepare.py" "$K/tools/kirkwood-sim" "$U/guest" "$1"
cd "$1"
test ! -e "$U/STOP"
python3 -B guest.py run:d16:up:write >log 2>&1 || { tail -n 16 log; tail -n 26 run/console; exit 1; }
tr -d "\r" < run/console > console.lf
grep -x 'PASS-UNIFIED' console.lf
grep -x 'PASS-RA-UNIFIED' console.lf
grep -E '^(UNIFIED |OK |BOUNDARY |RA mode=|RA-RESTORED |VERIFIED |FINISH )' console.lf
