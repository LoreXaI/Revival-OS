#!/bin/bash
# Stage a private tree for the existing G13 runner. Never boot or flash anything.
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "usage: $0 REPO TRACE_DIR NEW_DIR" >&2; exit 2; }
R=$(realpath -e "$1")
trace=$(realpath -e "$2")
root=$(realpath -m "$3")
[[ $root =~ ^/dev/shm/[a-zA-Z0-9._/-]+$ && ! -e $root && ! -L $3 ]]
S=$(cd "$(dirname "$0")/../../.." && pwd -P)
L=$R/out/lab-results
prev=11f62d77d875f4bd9d5f309120771cd2bef9480f
pin() { echo "$1  $2" | sha256sum --check; }
pin 6a5e372f51bcc4e4e4cbf3967a86881019f6c333c946a3c2fe454be53c9c1acc "$R/tools/raid1-bbl-01/g13.py"
pin 1b4f55409014adafe4b27f68c3a64da8ad846d8dbc8ce88cc1f73d9d5aa7e3e6 "$S/qk01/inputs.json"
pin 1a018432613a939c25d6d538122ebd5f6e4db5d937d2172c422f54e5e4130846 "$S/qk01/guest/__init__.py"
pin de3230c722dda9fcf8958c84e5a38ec8ee9a75b921bb6786afb7f18cf077ca4d "$trace/build.json"
cmp "$trace/build.json" "$L/diag-v3/c/rr-final/trace.json"
mkdir "$root" "$root/previous" "$root/lab"
git -C "$R" archive "$prev" tools/raid1-opt-01/guest tools/raid1-opt-02/guest \
    buildroot/full-system buildroot/phase5 | tar -xf - -C "$root/previous"
lab=$root/lab
work=$lab/lab-results/raid1-opt-01/c
qk=$lab/worktrees/kirkwood-sim/tools/kirkwood-sim
image=arch/arm/boot/zImage
mkdir -p "$qk" "$work" "$lab/lab-results/raid1-opt-02/c" "$lab/lab-results/diag-v3/c/rr-final/residual/g13"
ln -s "$S/qk01" "$qk/qk01"
for name in legacy-compat r4-root-md; do
    test -d "$R/out/$name"
    ln -s "$R/out/$name" "$lab/$name"
done
recipe=$lab/lab-results/diag-v3/c/rr-final/residual/g13/recipe
mkdir "$recipe"
cp "$L/diag-v3/c/rr-final/residual/g13/recipe"/{read.c,reboot.sh,retry.py,retry.sh} "$recipe/"
mkdir "$work/modules" "$lab/lab-results/raid1-opt-02/c/kit"
cp "$L/raid1-opt-01/c/modules"/LDMIA.{ko,note} "$work/modules/"
cp "$L/raid1-opt-02/c/kit"/U.{ko,note} "$lab/lab-results/raid1-opt-02/c/kit/"
# b.inputs authenticates the historical native zImage before retry.py substitutes trace.
install -D -m 400 "$L/raid1-opt-02/c/kit/native" "$work/build/linux-6.12.119/$image"
pin c646275046a2d25ce0dc8ced7fd4b296bf4aec557ccf00db4633c2ddf12ff67e "$work/build/linux-6.12.119/$image"
install -D -m 400 "$trace/obj/$image" "$root/previous/trace/obj/$image"
pin 0617104b59e22ef2e085a6d7f631ed4fceb9ba8482be71a6f1a545481d435b52 "$root/previous/trace/obj/$image"
