#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=${1:?Usage: install-platform-config.sh STAGED_ROOT}
[ "$#" -eq 1 ]
install -D -m 0644 "$here/platform.sh" "$target/usr/libexec/revival/config/platform.sh"
install -D -m 0755 "$here/S39revival-system-config" "$target/etc/init.d/S39revival-system-config"
