#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=${1:?Usage: install-rtc-time.sh STAGED_ROOT}
[ "$#" -eq 1 ]
test -x "$target/usr/sbin/revival-state"
install -D -m 0755 "$here/S42revival-rtc-time" "$target/etc/init.d/S42revival-rtc-time"
