#!/bin/sh
set -eu
[ "$#" -eq 3 ] || [ "$#" -eq 4 ] || {
    printf '%s\n' 'Usage: install-remote-access.sh STAGED_ROOT CC JANSSON_DIR [TELNET_BUSYBOX_DIR]' >&2
    exit 2
}
target=$(realpath -e -- "$1")
cc=$(realpath -s -- "$2")
[ "$target" != / ] && [ -x "$cc" ]
jansson=$3
telnet=${4:-}
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -r -- "$tmp"' EXIT

for helper in power-action remote-access; do
    if [ -n "$jansson" ]; then
        set -- -I"$jansson/include" "$here/$helper.c" "$jansson/lib/libjansson.a"
    else
        set -- "$here/$helper.c" -ljansson
    fi
    "$cc" -std=c11 -Os -Wall -Wextra -Werror "$@" -o "$tmp/$helper"
    readelf -h "$tmp/$helper" | grep -Eq 'Machine:[[:space:]]+ARM'
    install -D -m 0755 "$tmp/$helper" "$target/usr/libexec/revival/$helper"
done

if [ -x "$target/usr/sbin/sshd" ] && [ -x "$target/usr/libexec/revival/sftp-keygen" ]; then
    if [ -n "$jansson" ]; then
        set -- -I"$jansson/include" "$jansson/lib/libjansson.a"
    else
        set -- -ljansson
    fi
    "$cc" -std=c11 -Os -Wall -Wextra -Werror "$here/sftp-data.c" \
        "$here/../access/share-policy.c" "$@" -lcrypto -o "$tmp/revival-sftp-data"
    readelf -h "$tmp/revival-sftp-data" | grep -Eq 'Machine:[[:space:]]+ARM'
    install -D -m 0755 "$tmp/revival-sftp-data" "$target/usr/sbin/revival-sftp-data"
    install -D -m 0755 "$here/sftp-volume" "$target/usr/libexec/revival/sftp-volume"
fi

if [ -n "$telnet" ]; then
    telnet=$(realpath -e -- "$telnet")
    (cd "$telnet" && sha256sum -c SHA256SUMS)
    for feature in BUSYBOX TELNETD TCPSVD SH_IS_NONE; do grep -Fxq "CONFIG_$feature=y" "$telnet/.config"; done
    readelf -h "$telnet/busybox" | grep -Eq 'Machine:[[:space:]]+ARM'
    "$cc" -std=c11 -Os -Wall -Wextra -Werror "$here/telnet-session.c" -lcrypt -o "$tmp/telnet-session"
    install -D -m 0755 "$tmp/telnet-session" "$target/usr/libexec/revival/telnet-session"
    install -D -m 0755 "$telnet/busybox" "$target/usr/libexec/revival/telnet/busybox"
    install -D -m 0755 "$here/remote-adapter" "$target/usr/libexec/revival/config/adapters/remote"
    install -D -m 0644 "$here/remote.json" "$target/usr/libexec/revival/config/domains/remote.json"
    if [ -f "$target/etc/passwd" ]; then
        if ! grep -Fxq 'revival-telnet:x:453:453:Revival lab Telnet:/tmp:/bin/sh' "$target/etc/passwd"; then
            ! awk -F: '$1=="revival-telnet" || $3==453 {duplicate=1} END {exit !duplicate}' "$target/etc/passwd" || exit 1
            printf '%s\n' 'revival-telnet:x:453:453:Revival lab Telnet:/tmp:/bin/sh' >> "$target/etc/passwd"
        fi
    fi
    if [ -f "$target/etc/group" ]; then
        if ! grep -Fxq 'revival-telnet:x:453:' "$target/etc/group"; then
            ! awk -F: '$1=="revival-telnet" || $3==453 {duplicate=1} END {exit !duplicate}' "$target/etc/group" || exit 1
            printf '%s\n' 'revival-telnet:x:453:' >> "$target/etc/group"
        fi
    fi
fi
