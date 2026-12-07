#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$1
test -x "$target/usr/sbin/revival-state"
test -x "$target/usr/sbin/revival-raid-read-only"
install -D -m 0755 "$here/revival-raid-startup" "$target/usr/sbin/revival-raid-startup"
ln -sfn /usr/sbin/revival-raid-startup "$target/etc/init.d/S37revival-raid-startup"
