#!/bin/sh
set -eu
[ "$#" -eq 2 ]
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
root=$(realpath -e -- "$1")
[ "$root" != / ]
cc=$2
build=$(mktemp -d)
trap 'rm -r -- "$build"' EXIT

if [ -n "${REVIVAL_CONFIG_JANSSON:-}" ]; then
    jansson=$(realpath -e -- "$REVIVAL_CONFIG_JANSSON")
    set -- -I"$jansson/include" "$jansson/lib/libjansson.a"
else
    set -- -ljansson
fi
"$cc" -std=c11 -O2 -Wall -Wextra -Werror "$here/revival-apps.c" "$@" -lcrypto -lz -o "$build/revival-apps"
if [ -n "${REVIVAL_APP_SIGNER:-}" ]; then
    openssl rsa -pubin -in "$REVIVAL_APP_SIGNER" -pubout -out "$build/app-signers.pem"
    openssl asn1parse -in "$build/app-signers.pem" | awk '
        /OBJECT[[:space:]]*:rsaEncryption$/ {rsa++}
        END {exit rsa!=1}
    '
    openssl rsa -pubin -in "$build/app-signers.pem" -noout -text | awk '
        NR==1 && /^Public-Key: \([0-9]+ bit\)$/ {gsub(/[^0-9]/, "", $0); ok=$0+0>=2048}
        END {exit !ok}
    '
    install -D -m 0644 "$build/app-signers.pem" "$root/etc/revival/app-signers.pem"
fi
install -D -m 0755 "$build/revival-apps" "$root/usr/sbin/revival-apps"
install -D -m 0644 "$here/app-swupdate.cfg" "$root/etc/revival/app-swupdate.cfg"
