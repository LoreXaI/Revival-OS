#!/bin/sh
# Usage: sh stage.sh CLEAN_REPO EMPTY_DEST (all absolute). Host, no mounts.
set -eu
: "${CC:?}" "${XCC:?}" "${JA:?}" "${UT:?}"
case "$1:$2" in /*:/*) ;; *) exit 2 ;; esac
dest=$2
mkdir -m 700 "$dest"
cd "$1/buildroot/full-system"
sh install-storage-health.sh "$dest" "$CC"
REVIVAL_CONFIG_JANSSON=$JA sh storage-protection/install-storage-protection.sh "$dest" "$XCC"
REVIVAL_IDENTIFY_PORTS='' sh storage-layout/install-storage-layout.sh "$dest" "$XCC" "$JA" "$UT"
sh storage-events/install-storage-events.sh "$dest"
for tool in revival-raid-read-write revival-raid-read-only revival-raid-startup storage-maintenance/revival-storage-maintenance; do
    install -m 0755 "$tool" "$dest/usr/sbin/"
done
"$CC" -O2 -std=c11 -Wall -Wextra -Werror ../../ui/phase4/telemetry.c -o "$dest/usr/libexec/revival-telemetry"
sh ../package/revival-lan-observer/render-index.sh 1 1 "$dest/usr/share/revival-observer/public"
