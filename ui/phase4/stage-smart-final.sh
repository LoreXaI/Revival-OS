#!/bin/sh
# Usage: CC=/absolute/path/to/arm-linux-gcc sh stage-smart-final.sh NEW_DIRECTORY
# Stage just the five changed files. Never opens a device or changes an image.
set -eu
: "${CC:?specify the candidate ARM compiler}"
[ "$#" = 1 ] && [ -n "$1" ] || exit 2
mkdir -m 700 -- "$1"
dest=$(CDPATH='' cd "$1" && pwd)
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
sh ../../buildroot/package/revival-lan-observer/render-index.sh 1 1 "$tmp"
assets=usr/share/revival-observer/public
mkdir -p "$dest/$assets" "$dest/usr/libexec"
for file in index.html view-storage-recovery.js view-storage-maintenance.js storage.css; do
    install -m 0644 "$tmp/$file" "$dest/$assets/$file"
done
"$CC" -O2 -std=c11 -Wall -Wextra -Werror telemetry.c -o "$dest/usr/libexec/revival-telemetry"
chmod 0755 "$dest/usr/libexec/revival-telemetry"
cd "$dest"
sha256sum usr/libexec/revival-telemetry "$assets"/*
