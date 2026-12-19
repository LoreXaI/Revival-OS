#!/bin/bash
# Prepare a verified r4 kernel tree with an explicit Ethernet experiment stage.
set -euo pipefail
umask 077

if [[ $# != 3 ]]; then
    printf 'Usage: %s LINUX_6.12.119_TAR_XZ NEW_SOURCE stock|eth00|eth01|eth02|eth03|eth04\n' "$0" >&2
    exit 2
fi
case "$3" in
    stock) count=0 ;;
    eth00) count=1 ;;
    eth01) count=2 ;;
    eth02) count=3 ;;
    eth03) count=4 ;;
    eth04) count=5 ;;
    *) printf 'Unknown Ethernet experiment stage.\n' >&2; exit 2 ;;
esac
repo=$(CDPATH='' cd -- "$(dirname -- "$0")/../.." && pwd)
archive=$(realpath -e -- "$1")
output=$(realpath -s -- "$2")
series="$repo/kernel/patches/6.12/ethernet"
expected=$(awk '$1 == "sha256" && $3 == "linux-6.12.119.tar.xz" {print $2}' \
    "$repo/buildroot/patches/linux/linux.hash")
[[ $expected =~ ^[0-9a-f]{64}$ ]]
printf '%s  %s\n' "$expected" "$archive" | sha256sum --check
mkdir -- "$output"
tar -xJf "$archive" --strip-components=1 -C "$output"
for diff in "$repo/buildroot/board/ts419/patches/linux/"*.patch; do
    patch --directory="$output" --batch --forward --fuzz=0 -p1 < "$diff"
done
mapfile -t patches < "$series/series"
[[ "${#patches[@]}" -eq 5 ]]
for diff in "${patches[@]:0:count}"; do
    patch --directory="$output" --batch --forward --fuzz=0 -p1 < "$series/$diff"
done
printf 'Prepared %s at %s\n' "$3" "$output"
