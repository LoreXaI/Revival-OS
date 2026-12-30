#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# Four host-only applet sets for nofork.py. No install or firmware output.
set -eu
umask 077
export LC_ALL=C
test "$#" = 3 || { echo "usage: $0 busybox-1.37.0.tar.bz2 buildroot-2025.02.20 NEW_DIRECTORY" >&2; exit 64; }
here=$(CDPATH='' cd "$(dirname "$0")" && pwd)
tarball=$(realpath -e "$1")
pkg=$(realpath -e "$2/package/busybox")
fragment=$here/../../../buildroot/full-system/busybox.fragment
check_pin() {
    test "$(sha256sum < "$1" | cut -d' ' -f1)" = "$2" || { echo "wrong input $1" >&2; exit 1; }
}
check_pin "$tarball" 3311dff32e746499f4df0d5df04d7eb396382d7e108bb9250e7b519b837043a4
check_pin "$fragment" e30e45440f5cc3e158c1c667509ff760e8fc09b78158abec8451dcd4b06f8f6a
test "$(cd "$pkg" && cat busybox.config *.patch | sha256sum | cut -d' ' -f1)" = 1cd282bea08794a6286a6e786a54140b12e1a437a4d6d736aec2efa3904ab65f
mkdir -- "$3"
dest=$(realpath -e "$3")
case "$dest" in *[!a-zA-Z0-9._/-]*) exit 64 ;; esac
test "${#dest}" -lt 160
mkdir "$dest/base"
tar -xjf "$tarball" --strip-components=1 -C "$dest/base"
for f in "$pkg"/*.patch; do
    patch --batch --no-backup-if-mismatch -s -d "$dest/base" -p1 < "$f"
done
for k in ref stand nf solo; do
    cp -a "$dest/base" "$dest/$k"
    cd "$dest/$k"
    cp "$pkg/busybox.config" .config
    while IFS= read -r item; do
        sed -i "/^\(# \)\?${item%=*}[ =]/d" .config
        echo "$item" >>.config
    done < "$fragment"
    case "$k" in stand|nf) sed -i 's/^# CONFIG_FEATURE_SH_STANDALONE is not set/CONFIG_FEATURE_SH_STANDALONE=y/' .config ;; esac
    case "$k" in nf|solo) sed -i 's/^# CONFIG_FEATURE_SH_NOFORK is not set/CONFIG_FEATURE_SH_NOFORK=y/' .config ;; esac
    yes '' | make -s oldconfig > "$dest/$k.config.log" 2>&1
    make -s -j"${JOBS:-2}" busybox > "$dest/$k.build.log" 2>&1
    sha256sum .config busybox
done
