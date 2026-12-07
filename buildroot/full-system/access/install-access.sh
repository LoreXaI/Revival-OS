#!/bin/sh
set -eu
[ "$#" -ge 2 ] && [ "$#" -le 3 ] || { echo 'Usage: install-access.sh STAGING_ROOT ARM_CC [JANSSON_BUILD]' >&2; exit 2; }
root=$(realpath -e -- "$1")
cc=$(realpath -s -- "$2")
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
test "$root" != / && test -x "$cc"
build=$(mktemp -d)
trap 'rm -rf -- "$build"' EXIT
trap 'exit 1' HUP INT TERM
if [ -n "${3:-}" ]; then
    jansson=$(realpath -e -- "$3")
    set -- -I"$jansson/include" "$jansson/lib/libjansson.a"
else
    set -- -ljansson
fi
for command in revival-access revival-accounts; do
    if [ "$command" = revival-access ]; then
        "$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/$command.c" "$here/share-policy.c" "$here/file-operations.c" "$@" -lcrypto -o "$build/$command"
    else
        "$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/$command.c" "$@" -lcrypto -o "$build/$command"
    fi
    readelf -h "$build/$command" | grep -Eq 'Machine:[[:space:]]+ARM'
    install -D -m 0755 "$build/$command" "$root/usr/sbin/$command"
done
install -D -m 0755 "$here/S36revival-accounts" "$root/etc/init.d/S36revival-accounts"
