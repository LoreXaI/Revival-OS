#!/bin/sh
# The verifier is an explicit, local build input, never a network boot dependency.
set -eu
[ "$#" = 3 ]
here=$(dirname "$(realpath "$0")")
root=$(realpath -e "$1")
test "$root" != /
sh "$here/install-verifier.sh" "$3" "$root"
build=$(mktemp -d)
trap 'rm -r -- "$build"' EXIT
flags=
if [ -n "${REVIVAL_SMART_GPG:-}" ]; then
    sh "$here/install-gpg.sh" "$REVIVAL_SMART_GPG" "$root"
    install -Dm700 "$here/verify-renewal" "$root/usr/libexec/revival/verify-renewal"
    flags=-DSMART_RENEWAL
fi
"$2" $flags -std=c11 -O2 -Wall -Wextra -Werror -s "$here/smart-admin.c" \
    -lcurl -lcrypto -o "$build/admin"
LC_ALL=C readelf -h "$build/admin" | grep -Eq 'Machine:[[:space:]]+ARM'
install -Dm700 "$build/admin" "$root/usr/libexec/revival/smart-admin"
install -Dm755 "$here/S42revival-smart-db" "$root/etc/init.d/S42revival-smart-db"
