#!/bin/bash
# New scratch directory only. Never run Kconfig against the reference guest.
set -euo pipefail
umask 077
here=$(realpath "$(dirname "$0")")
L=$(realpath "${K0:?}/source")
: "${I:?}" "${CC:?}"
test "$K" = "$I/kernel" && test "${I:0:1}" = / || exit 1
mkdir "$K" "$I/module"
cp -a --reflink=auto "$K0/." "$K/"
"$L/scripts/config" --file "$K/.config" -e FTRACE -e ENABLE_DEFAULT_TRACERS -e PROFILING
flags=(ARCH=arm CROSS_COMPILE="${CC%gcc}")
make -C "$L" O="$K" "${flags[@]}" olddefconfig
grep -qx CONFIG_TRACEPOINTS=y "$K/.config"
make -C "$L" O="$K" "${flags[@]}" -j"${JOBS:-4}" zImage modules
cp "$here/meter.c" "$here/Kbuild" "$I/module/"
make -C "$K" M="$I/module" "${flags[@]}" modules
