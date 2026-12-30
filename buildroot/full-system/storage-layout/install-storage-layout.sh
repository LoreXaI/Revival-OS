#!/bin/sh
set -eu
if [ "$#" -lt 2 ] || [ "$#" -gt 4 ]; then
    printf '%s\n' 'Usage: install-storage-layout.sh STAGING_ROOT ARM_CC [JANSSON_BUILD] [UTIL_LINUX_BUILD|inventory]' >&2
    exit 2
fi
stage=$1
cc=$2
jansson=${3:-}
util=${4:-}
source_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
install -d "$stage/usr/libexec/revival" "$stage/etc/init.d"
set -- "$source_dir/storage-layout.c"
# Only a per-unit p1 build may opt into visually qualified green indicators.
# The shared template and inventory-only images never provision a profile.
ports=${REVIVAL_IDENTIFY_PORTS:-}
case "$ports" in
    '') mask=0 ;;
    1|2) mask=$ports ;;
    1,2) mask=3 ;;
    *) echo "Invalid qualified SATA ports" >&2; exit 2 ;;
esac
if [ "$mask" != 0 ] && [ "$util" = inventory ]; then
    echo "Identification requires the full storage backend" >&2
    exit 2
fi
set -- "-DREVIVAL_IDENTIFY_PORT_MASK=$mask" "$@"
case "$util" in
    inventory) ;;
    '')
        set -- -DSTORAGE_FDISK "$@" -lfdisk -lblkid
        ;;
    *)
        set -- -DSTORAGE_FDISK -DSTORAGE_STATIC_UTIL -I"$util/libfdisk/src" -I"$util/libblkid/src" "$@" \
            "$util/.libs/libfdisk.a" "$util/.libs/libblkid.a" "$util/.libs/libuuid.a"
        ;;
esac
if [ -n "$jansson" ]; then
    set -- -I"$jansson/include" "$@" "$jansson/lib/libjansson.a"
else
    set -- "$@" -ljansson
fi
"$cc" -std=c11 -Wall -Wextra -Werror -O2 -s "$@" -lcrypto -o "$stage/usr/libexec/revival/storage-layout"
chmod 0755 "$stage/usr/libexec/revival/storage-layout"
install -m 0755 "$source_dir/S37revival-sata" "$stage/etc/init.d/S37revival-sata"
install -m 0755 "$source_dir/storage-layout-managed" "$stage/usr/libexec/revival/storage-layout-managed"
install -d -m 0755 "$stage/srv/revival/volumes"
install -m 0755 "$source_dir/storage-volumes" "$stage/usr/libexec/revival/storage-volumes"
install -m 0644 "$source_dir/storage-raid-common.sh" "$stage/usr/libexec/revival/storage-raid-common.sh"
install -m 0755 "$source_dir/storage-raid-boot" "$stage/usr/libexec/revival/storage-raid-boot"
install -m 0755 "$source_dir/storage-raid-rejoin" "$stage/usr/libexec/revival/storage-raid-rejoin"
install -m 0755 "$source_dir/storage-raid-assemble" "$stage/usr/libexec/revival/storage-raid-assemble"
install -m 0755 "$source_dir/storage-raid-replace" "$stage/usr/libexec/revival/storage-raid-replace"
install -m 0755 "$source_dir/S38revival-storage-volumes" "$stage/etc/init.d/S38revival-storage-volumes"
if [ "$mask" != 0 ]; then
    install -d "$stage/etc/revival"
    printf 'v1 qu43-v1.3-a125-uart0 0000:01:00.0 %s\n' "$ports" |
        install -m 0600 /dev/stdin "$stage/etc/revival/storage-identify"
fi
if [ "$util" != inventory ]; then
    "$cc" -std=c11 -Wall -Wextra -Werror -O2 -s "$source_dir/storage-bbl-meta.c" -lcrypto \
        -o "$stage/usr/libexec/revival/storage-bbl-meta"
    chmod 0755 "$stage/usr/libexec/revival/storage-bbl-meta"
fi
