#!/bin/sh
set -eu
[ "$#" -eq 3 ] || { printf '%s\n' 'Usage: install-network-control.sh STAGED_ROOT CC JANSSON_DIR' >&2; exit 2; }
target=$(realpath -e -- "$1")
cc=$(realpath -s -- "$2")
[ "$target" != / ] && [ -x "$cc" ]
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT
if [ -n "$3" ]; then
    jansson=$(realpath -e -- "$3")
    set -- -I"$jansson/include" "$here/network-change.c" "$jansson/lib/libjansson.a"
else
    set -- "$here/network-change.c" -ljansson
fi
"$cc" -std=c11 -Os -Wall -Wextra -Werror "$@" -lcrypto -o "$tmp/network-change"
readelf -h "$tmp/network-change" | grep -Eq 'Machine:[[:space:]]+ARM'
install -D -m 0755 "$tmp/network-change" "$target/usr/libexec/revival/network-change"
install -D -m 0755 "$here/network-native" "$target/usr/libexec/revival/network-native"
