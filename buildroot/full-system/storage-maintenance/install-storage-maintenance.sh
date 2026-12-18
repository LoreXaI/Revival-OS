#!/bin/sh
set -eu
[ "$#" -eq 2 ] || { printf '%s\n' 'Usage: install-storage-maintenance.sh STAGED_ROOT ARM_CC' >&2; exit 2; }
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(realpath -e -- "$1")
cc=$(realpath -s -- "$2")
[ "$target" != / ] && [ -x "$cc" ]
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT
"$cc" -std=c11 -Os -Wall -Wextra -Werror "$here/sync-journal.c" -o "$tmp/sync"
"$cc" -std=c11 -Os -Wall -Wextra -Werror "$here/observe-md.c" -o "$tmp/observe-md"
"$cc" -std=c11 -Os -Wall -Wextra -Werror "$here/../workload/observe.c" -o "$tmp/workload-observe"
readelf -h "$tmp/sync" | grep -Eq 'Machine:[[:space:]]+ARM'
readelf -h "$tmp/observe-md" | grep -Eq 'Machine:[[:space:]]+ARM'
readelf -h "$tmp/workload-observe" | grep -Eq 'Machine:[[:space:]]+ARM'
install -D -m 0755 "$here/revival-storage-maintenance" "$target/usr/sbin/revival-storage-maintenance"
install -D -m 0644 "$here/../storage-layout/storage-raid-common.sh" "$target/usr/libexec/revival/storage-raid-common.sh"
install -D -m 0755 "$tmp/sync" "$target/usr/libexec/revival/storage-maintenance-sync"
install -D -m 0755 "$tmp/observe-md" "$target/usr/libexec/revival/storage-maintenance-md"
install -D -m 0755 "$tmp/workload-observe" "$target/usr/libexec/revival/workload-observe"
