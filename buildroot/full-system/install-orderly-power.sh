#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=${1:?Usage: install-orderly-power.sh STAGED_ROOT}
[ "$#" -eq 1 ]

install -D -m 0755 "$here/revival-orderly-power" "$target/usr/sbin/revival-orderly-power"
