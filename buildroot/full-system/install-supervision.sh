#!/bin/sh
set -eu

here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
target=${1:?Usage: install-supervision.sh STAGED_ROOT [ARM_CC]}
[ "$#" -eq 1 ] || { [ "$#" -eq 2 ] && [ -n "$2" ]; }

install -D -m 0644 "$here/service-recovery.sh" "$target/usr/lib/revival/service-recovery.sh"
if [ "$#" -eq 2 ]; then
    python3 -B "$here/install-native-supervisor.py" "$target" "$2"
else
    install -D -m 0755 "$here/revival-supervise" "$target/usr/sbin/revival-supervise"
fi
install -D -m 0755 "$here/revival-watchdog-policy" "$target/usr/sbin/revival-watchdog-policy"
install -D -m 0755 "$here/S58revival-supervise" "$target/etc/init.d/S58revival-supervise"
