#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# No network or guest services. Reuse the candidate's existing ARM test roots.
set -euo pipefail
: "${HEADERS:?target headers}" "${CC:?ARM compiler}" "${QEMU:?qemu-arm}"
test "$#" = 3
source_dir=$(realpath -e "$1")
root=$(realpath -e "$2")
out=$(realpath -m "$3")
here=$(dirname "$(realpath "$0")")
mkdir -m 700 "$out"
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT
lib=$root/usr/lib
"$CC" -std=gnu11 -Wall -Wextra -Werror -O2 -fno-builtin-memcpy -fno-builtin-malloc \
    -I"$HEADERS" -I"$source_dir/tools/smb-s1" -I"$source_dir/buildroot/full-system/samba-s1" \
    "$here/workspace.c" -pthread -Wl,--wrap=malloc,--wrap=memcpy -L"$lib" \
    "-Wl,-rpath-link,$lib:$root/lib" -l:libnettle.so.8 -o "$out/check"
for profile in standard aligned; do
    timeout 60 "$QEMU" -cpu arm926 -L "$root" "$out/check" "$profile" \
        > "$out/$profile.csv" 2> "$out/$profile-layout.csv"
done
cmp "$out/standard.csv" "$out/aligned.csv"
cat "$out/"*-layout.csv
