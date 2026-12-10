#!/bin/sh
set -eu
[ "$#" -eq 3 ]
target=$(realpath -e -- "$1")
helper=$(realpath -e -- "$2")
[ "$target" != / ]
header=$(readelf -W -h "$helper")
attributes=$(readelf -W -A "$helper")
printf '%s\n' "$header" | grep -Eq 'Machine:[[:space:]]+ARM$'
printf '%s\n' "$header" | grep -Eq 'Flags:.*Version5 EABI'
printf '%s\n' "$attributes" | grep -Eq 'Tag_CPU_arch: v5TEJ?$'
if printf '%s\n' "$attributes" | grep -Fq 'Tag_ABI_VFP_args: VFP registers'; then
    exit 1
fi
if [ "$3" != - ]; then
    key=$(realpath -e -- "$3")
    openssl pkey -pubin -in "$key" -noout
    openssl asn1parse -in "$key" | grep -Eq 'OBJECT[[:space:]]*:ED25519$'
fi
install -D -m 0755 "$helper" "$target/usr/libexec/revival/usb-release-rescue"
if [ "$3" != - ]; then
    install -D -m 0644 "$key" "$target/etc/revival/usb-release-signers.pem"
fi
install -D -m 0755 "$(dirname -- "$0")/S99revival-system-update" \
    "$target/etc/init.d/S99revival-system-update"
