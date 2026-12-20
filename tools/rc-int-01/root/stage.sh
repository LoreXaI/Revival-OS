#!/bin/bash
# Rebuild the resident delta after r4 using the existing source kit.
set -euo pipefail
umask 077
: "${CC:?Bootlin arm-linux-gcc}" "${KIT:?storage-source directory}" "${UTIL:?built static util-linux}"
stage=$(realpath -m "$1")
base=$(realpath -e "$2")
root=$(cd "$(dirname "$0")/../../.." && pwd)
fs=$root/buildroot/full-system
python3 -B "$root/tools/rc-int-01/root/pins.py" "$base"
mkdir "$stage"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
ln -s "$base/usr/lib/libcrypto.so.3" "$tmp/libcrypto.so"
export REVIVAL_CONFIG_JANSSON="$KIT/inputs"
export C_INCLUDE_PATH="$KIT/inputs/arm-linux-gnueabi"
export ARM_CC="$CC" RC_LIB="$tmp"
cat >"$tmp/cc" <<'SH'
#!/bin/sh
exec "$ARM_CC" -L"$RC_LIB" "$@"
SH
chmod 700 "$tmp/cc"
CC="$tmp/cc"
sh "$fs/storage-layout/install-storage-layout.sh" "$stage" "$CC" "$REVIVAL_CONFIG_JANSSON" "$UTIL"
sh "$fs/storage-protection/install-storage-protection.sh" "$stage" "$CC"
for file in revival-raid-read-only revival-raid-read-write revival-raid-startup revival-supervise; do
    install -Dm755 "$fs/$file" "$stage/usr/sbin/$file"
done
install -m755 "$fs/S38revival-raid-read-write" "$stage/etc/init.d/"
sh "$root/buildroot/package/revival-lan-observer/render-index.sh" 1 1 "$stage/usr/share/revival-observer/public"
for file in storage-layout storage-protection; do
    readelf -h "$stage/usr/libexec/revival/$file" | grep -Eq 'Machine:[[:space:]]+ARM'
    diff -u <(readelf -d "$base/usr/libexec/revival/$file" | grep NEEDED) \
        <(readelf -d "$stage/usr/libexec/revival/$file" | grep NEEDED)
done
