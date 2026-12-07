#!/bin/sh
set -eu
[ "$#" -eq 3 ]
target=$(realpath -e -- "$1")
helper=$(realpath -e -- "$2")
key=$(realpath -e -- "$3")
[ "$target" != / ]
header=$(readelf -W -h "$helper")
attributes=$(readelf -W -A "$helper")
printf '%s\n' "$header" | grep -Eq 'Machine:[[:space:]]+ARM$'
printf '%s\n' "$header" | grep -Eq 'Flags:.*Version5 EABI'
printf '%s\n' "$attributes" | grep -Eq 'Tag_CPU_arch: v5TEJ?$'
if printf '%s\n' "$attributes" | grep -Fq 'Tag_ABI_VFP_args: VFP registers'; then
    exit 1
fi
openssl pkey -pubin -in "$key" -noout
openssl asn1parse -in "$key" | grep -Eq 'OBJECT[[:space:]]*:ED25519$'
install -D -m 0755 "$helper" "$target/usr/libexec/revival/usb-release-rescue"
install -D -m 0644 "$key" "$target/etc/revival/usb-release-signers.pem"
install -D -m 0755 "$(dirname -- "$0")/S99revival-system-update" \
    "$target/etc/init.d/S99revival-system-update"
