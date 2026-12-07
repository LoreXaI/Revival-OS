#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=$1
install -D -m 0755 "$here/revival-state" "$target/usr/sbin/revival-state"
install -d -m 0700 "$target/var/lib/revival-state"
ln -sfn /usr/sbin/revival-state "$target/etc/init.d/S35revival-state"
