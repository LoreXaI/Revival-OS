#!/bin/sh
set -eu
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(realpath -e -- "$1")
[ "$target" != / ]
cc=${2:-"${HOST_DIR:?}/bin/arm-linux-gcc"}
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
"$cc" -std=c11 -Os -Wall -Wextra -Werror -s "$here/work-exec.c" -o "$build/work-exec"
LC_ALL=C readelf -h "$build/work-exec" | grep -Eq 'Machine:[[:space:]]+ARM'
install -D -m 0755 "$build/work-exec" "$target/usr/libexec/revival-work-exec"
