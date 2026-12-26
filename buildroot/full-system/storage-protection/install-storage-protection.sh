#!/bin/sh
set -eu
[ "$#" -eq 2 ]
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$(realpath -e -- "$1")
cc=$2
[ "$target" != / ]
build=$(mktemp -d)
trap 'rm -r -- "$build"' EXIT
if [ -n "${REVIVAL_CONFIG_JANSSON:-}" ]; then
    set -- -I"$REVIVAL_CONFIG_JANSSON/include" "$REVIVAL_CONFIG_JANSSON/lib/libjansson.a"
else
    set -- -ljansson
fi
"$cc" -std=c11 -O2 -s -Wall -Wextra -Werror "$here/storage-protection.c" "$@" -o "$build/evaluator"
readelf -h "$build/evaluator" | grep -Eq 'Machine:[[:space:]]+ARM'
install -D -m 0755 "$build/evaluator" "$target/usr/libexec/revival/storage-protection"
install -D -m 0755 "$here/storage-protection-actions" "$target/usr/libexec/revival/storage-protection-actions"
install -D -m 0644 "$here/storage-protection.sh" "$target/usr/lib/revival/storage-protection.sh"
install -D -m 0755 "$here/protection-config" "$target/usr/libexec/revival/config/adapters/storage-protection"
install -D -m 0644 "$here/protection-domain.json" "$target/usr/libexec/revival/config/domains/storage-protection.json"
