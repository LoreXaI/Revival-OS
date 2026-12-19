#!/bin/bash
# Prepare a verified r4 kernel tree with an explicit Ethernet experiment stage.
set -euo pipefail
umask 077

if [[ $# != 3 ]]; then
    printf 'Usage: %s LINUX_6.12.119_TAR_XZ NEW_SOURCE stock|eth00|eth01|eth02|eth03|eth04|c1|c2|c3\n' "$0" >&2
    exit 2
fi
case "$3" in
    stock) legacy_count=0; c_count=0 ;;
    eth00) legacy_count=1; c_count=0 ;;
    eth01) legacy_count=2; c_count=0 ;;
    eth02) legacy_count=3; c_count=0 ;;
    eth03) legacy_count=4; c_count=0 ;;
    eth04) legacy_count=5; c_count=0 ;;
    c1) legacy_count=0; c_count=1 ;;
    c2) legacy_count=0; c_count=2 ;;
    c3) legacy_count=0; c_count=3 ;;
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
for diff in "${patches[@]:0:legacy_count}"; do
    patch --directory="$output" --batch --forward --fuzz=0 -p1 < "$series/$diff"
done
c_patches=(
    c1-mv643xx-native-tx-credit.patch
    c2-mv643xx-native-refill-credit.patch
    c3-mv643xx-refill-debt-turn.patch
)
for diff in "${c_patches[@]:0:c_count}"; do
    patch --directory="$output" --batch --forward --fuzz=0 -p1 < "$series/experiments/$diff"
done
printf 'Prepared %s at %s\n' "$3" "$output"
