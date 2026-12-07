#!/bin/sh
set -eu

target=${1:?Usage: install-rtorrent-service.sh STAGED_ROOT}
[ "$#" -eq 1 ]
test -x "$target/usr/sbin/revival-rtorrent"
test -x "$target/usr/sbin/revival-raid-read-write"
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
install -D -m 0644 "$here/rtorrent-network.sh" "$target/usr/lib/revival/rtorrent-network.sh"
ln -sfn /usr/sbin/revival-rtorrent "$target/etc/init.d/S53revival-rtorrent"
