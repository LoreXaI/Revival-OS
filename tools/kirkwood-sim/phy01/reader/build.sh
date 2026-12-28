#!/bin/bash
# New directory inside the private reader tree only. Requires Bootlin GCC.
set -euo pipefail
umask 077
cd "$(dirname "$0")"
[[ "$1" =~ ^v[0-9]+$ ]]
mkdir -m 700 "$1"
export TMPDIR="$PWD/$1" LC_ALL=C
: "${ARM_CC:?absolute path to arm-linux-gcc}"
echo "ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00  $ARM_CC" | sha256sum --status -c
cflags=(-std=c11 -Os -Wall -Wextra -Werror -pedantic -static)
for arch in host arm; do
    cmd=(cc)
    if [[ $arch == arm ]]; then cmd=("$ARM_CC" -march=armv5te -marm -msoft-float); fi
    "${cmd[@]}" "${cflags[@]}" reader96.c -o "$1/reader-$arch"
    "${cmd[@]}" "${cflags[@]}" reader96.c faults.c \
        -Wl,--wrap=read,--wrap=mincore,--wrap=close,--wrap=fstat64,--wrap=posix_fadvise64 \
        -o "$1/fault-$arch"
done
