#!/bin/bash
# Build the four native programs against the unmodified RC2 libraries.
set -euo pipefail
umask 077
: "${CC:?}" "${KIT:?}" "${WEB_HEADERS:?}"
[[ $# == 2 && $CC == /* && $KIT == /* && $WEB_HEADERS == /* ]]
p1=$(realpath -e "$1")
echo "67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa  $p1" | sha256sum --quiet -c -
out=$(realpath -m "$2")
mkdir -m 700 "$out"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$(dirname "$0")/../.."
export CC
debugfs -R "dump /usr/lib/libcrypto.so.3 $tmp/libcrypto.so" "$p1"
debugfs -R "dump /usr/lib/libcrypt.so.2.0.0 $tmp/libcrypt.so" "$p1"
test -s "$tmp/libcrypto.so" && test -s "$tmp/libcrypt.so" || exit 1
printf '%s\n' '#!/bin/sh' 'exec "$CC" -L"$(dirname "$0")" "$@"' > "$tmp/cc"
chmod 700 "$tmp/cc"
export C_INCLUDE_PATH="$KIT/inputs/arm-linux-gnueabi"
fs=buildroot/full-system
web=buildroot/package/revival-lan-observer
mkdir "$tmp/stage"
sh "$fs/access/install-access.sh" "$tmp/stage" "$tmp/cc" "$KIT/inputs"
mkdir -p "$out/usr/sbin" "$out/usr/libexec/revival-observer"
install -m 0755 "$tmp/stage/usr/sbin/"revival-{access,accounts} "$out/usr/sbin/"
flags=(-std=c11 -Wall -Wextra -Werror -I"$KIT/inputs/include")
libs=("$KIT/inputs/lib/libjansson.a" -lcrypto)
"$tmp/cc" "${flags[@]}" -Os "$fs/remote-access/sftp-data.c" "$fs/access/share-policy.c" "${libs[@]}" -o "$out/usr/sbin/revival-sftp-data"
"$tmp/cc" "${flags[@]}" -O2 -DREVIVAL_NATIVE_WEB -I"$WEB_HEADERS" "$web/admin-broker.c" "$web/web-session.c" "${libs[@]}" -lcrypt -o "$out/usr/libexec/revival-observer/admin-broker"
chmod 0755 "$out/usr/sbin/revival-sftp-data" "$out/usr/libexec/revival-observer/admin-broker"
(cd "$out" && sha256sum usr/sbin/* usr/libexec/revival-observer/*)
