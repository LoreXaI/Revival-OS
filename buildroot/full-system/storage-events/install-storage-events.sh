#!/bin/sh
set -eu
[ "$#" -eq 1 ] || exit 2
target=$(realpath -e -- "$1")
[ "$target" != / ] || exit 2
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
for library in storage-events-lib.sh storage-smart-trends.sh storage-alert-cache.sh; do
    install -D -m 0644 "$here/$library" "$target/usr/lib/revival/$library"
done
for entry in storage-event storage-md-event storage-alert-ack; do
    install -D -m 0755 "$here/$entry" "$target/usr/libexec/revival/$entry"
done
install -D -m 0755 "$here/revival-storage-events" "$target/usr/sbin/revival-storage-events"
install -D -m 0755 "$here/S44revival-storage-events" "$target/etc/init.d/S44revival-storage-events"
