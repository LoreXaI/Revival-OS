#!/bin/sh
set -eu

case "$#" in 2|3|4) ;; *) printf '%s\n' 'Usage: install-media-runtime.sh STAGED_ROOT ARM_CC [JANSSON_PREFIX [SQLITE_SYSROOT]]' >&2; exit 2 ;; esac
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$(realpath -e -- "$1")
[ "$root" != / ]
cc=$2
sqlite=${4:-$("$cc" -print-sysroot)}
if [ -n "${3:-}" ]; then
    jansson=$(realpath -e -- "$3")
    set -- -I"$jansson/include" "$jansson/lib/libjansson.a"
else
    set -- -ljansson
fi
stage=$(mktemp -d)
trap 'rm -r -- "$stage"' EXIT

for helper in enter runtime media-storage; do
    library=
    headers=
    if [ "$helper" = runtime ]; then
        headers=-I$sqlite/usr/include
        library=$sqlite/usr/lib/libsqlite3.so
    fi
    "$cc" -std=c11 -O2 -Wall -Wextra -Werror ${headers:+"$headers"} "$here/$helper.c" "$@" ${library:+"$library"} -o "$stage/$helper"
    install -D -m 0755 "$stage/$helper" "$root/usr/libexec/revival/media/$helper"
done
install -D -m 0755 "$here/revival-media" "$root/usr/sbin/revival-media"
install -D -m 0755 "$here/S54revival-media" "$root/etc/init.d/S54revival-media"

# Account publication requires these exact modes on the immutable source files.
chmod 0644 "$root/etc/passwd" "$root/etc/group"
chmod 0600 "$root/etc/shadow"
account='revival-media:x:455:455:Revival Media:/nonexistent:/bin/false'
group='revival-media:x:455:'
if ! grep -Fxq "$account" "$root/etc/passwd"; then
    ! awk -F: '$1=="revival-media" || $3==455 {collision=1} END {exit !collision}' "$root/etc/passwd" || exit 1
    printf '%s\n' "$account" >>"$root/etc/passwd"
fi
if ! grep -Fxq "$group" "$root/etc/group"; then
    ! awk -F: '$1=="revival-media" || $3==455 {collision=1} END {exit !collision}' "$root/etc/group" || exit 1
    printf '%s\n' "$group" >>"$root/etc/group"
fi
if ! grep -q '^revival-media:' "$root/etc/shadow"; then
    printf '%s\n' 'revival-media:!:0:0:99999:7:::' >>"$root/etc/shadow"
fi

crontab=$root/etc/cron/crontabs/root
entry='*/5 * * * * /usr/sbin/revival-media tick'
if ! grep -Fqx -- "$entry" "$crontab"; then
    printf '%s\n' "$entry" >>"$crontab"
fi
chmod 0600 "$crontab"
