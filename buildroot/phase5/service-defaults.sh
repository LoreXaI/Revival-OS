#!/bin/sh
set -eu

target=$1
manual="$target/usr/lib/revival/manual-init"
mkdir -p "$manual"
# rcS may source .sh scripts regardless of their execute bit.
# Keep network service startup scripts outside the rcS glob.
for init in "$target"/etc/init.d/S??*; do
    case "${init##*/}" in
        *samba*|*smb*|*nmb*|*nfs*|*rpcbind*|*ups*|*nut*|*dropbear*) mv "$init" "$manual/" ;;
    esac
done
