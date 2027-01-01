#!/bin/sh
# Fresh offline build of the exact 7.4 tarball used by the local SAT lab.
set -eu
umask 077
here=$(dirname "$(realpath "$0")")
tarball=$(realpath "$1")
echo "e9a61f641ff96ca95319edfb17948cd297d0cd3342736b2c49c99d4716fb993d  $tarball" | sha256sum -c -
export CC CXX="${CC%gcc}g++" AR="${CC%gcc}ar" STRIP="${CC%gcc}strip"
export LC_ALL=C SOURCE_DATE_EPOCH=1700000000
export CFLAGS='-Os -g0 -fPIE -D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64'
export CXXFLAGS="$CFLAGS" LDFLAGS='-pie'
mkdir "$2"
cd "$2"
tar -xzf "$tarball"
echo 'c0afeb70783dec94d7c0bb130fe79bdca1316cf871366d7a2463a65bfdc758a8  smartmontools-7.4/drivedb.h' | sha256sum -c -
python3 -B "$here"/../../buildroot/smart-profiles/prepare.py smartmontools-7.4
export CPPFLAGS="-I$HEADERS" LIBS="-L$ROOTFS/usr/lib -lnettle"
for mode in adaptive; do
    mkdir "$mode"
    (
        cd "$mode"
        set --
        if test "$mode" = adaptive; then set -- --without-drivedbdir; fi
        ../smartmontools-7.4/configure --host="$("$CC" -dumpmachine)" --prefix=/usr --sysconfdir=/etc --localstatedir=/var --without-libcap-ng --without-selinux --without-libsystemd "$@" >configure.log 2>&1
        make -j2 >build.log 2>&1
        "$STRIP" --strip-unneeded smartctl smartd
        make DESTDIR="$PWD/install" install >install.log 2>&1
        stat -c "%s %n" install/usr/sbin/*
        sha256sum smartctl
    )
done
