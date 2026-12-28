#!/bin/bash
# Scratch directory after build.sh, no active make or smoke test.
set -eu
dir=$(dirname "$(realpath "$0")")
root=$(realpath "$1")
tmp=$(realpath "$2")
. "$root/out/r4-root-md/env"
export TMPDIR="$tmp"
for profile in original smooth deadline gate sectors carry; do
    PYTHONPATH="$dir/../.." python3 -B -m sim08.release.instrument "$tmp" "$profile"
    make -s -C "$tmp/linux" O="$tmp/build" LOCALVERSION=-arm926-md-lab -j2 drivers/md/md.o >&2
    printf '%s\n' "$profile"
    "${CROSS_COMPILE}objdump" -dr "$tmp/build/drivers/md/md.o" |
        sed -n '/<md_do_sync>:/,/^$/p' | awk '/R_ARM_CALL.*(div|mod)/ {print $NF}' | sort | uniq -c
done
