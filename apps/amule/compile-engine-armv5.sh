#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    printf 'Usage: %s WORK SDK JOBS\n' "$0" >&2
    exit 2
fi
work=$(realpath -e -- "$1")
sdk=$(realpath -e -- "$2")
jobs=$3
sysroot=$("$sdk/bin/arm-linux-g++" -print-sysroot)
deps=$(realpath -e -- "$work/deps")
boost=$(realpath -e -- "$work/boost-headers")
export LC_ALL=C SOURCE_DATE_EPOCH=1793188129
umask 022

cat >"$work/toolchain.cmake" <<EOF
set(CMAKE_SYSTEM_NAME Linux)
set(CMAKE_SYSTEM_PROCESSOR arm)
set(CMAKE_C_COMPILER "$sdk/bin/arm-linux-gcc")
set(CMAKE_CXX_COMPILER "$sdk/bin/arm-linux-g++")
set(CMAKE_SYSROOT "$sysroot")
set(CMAKE_FIND_ROOT_PATH "$sysroot" "$deps" "$boost")
set(CMAKE_FIND_ROOT_PATH_MODE_PROGRAM NEVER)
set(CMAKE_FIND_ROOT_PATH_MODE_LIBRARY ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_INCLUDE ONLY)
set(CMAKE_FIND_ROOT_PATH_MODE_PACKAGE ONLY)
EOF

# The release tar records its verified tag in .git_archival.txt.
# System include paths keep upstream diagnostics active for aMule's own code.
cmake -S "$work/amule-3.2.0" -B "$work/amule-out" -G Ninja \
    -DCMAKE_TOOLCHAIN_FILE="$work/toolchain.cmake" -DCMAKE_BUILD_TYPE=MinSizeRel \
    -DCMAKE_INSTALL_PREFIX=/run/revival-apps/amule/payload \
    '-DCMAKE_INSTALL_RPATH=$ORIGIN/../lib' -DCMAKE_BUILD_WITH_INSTALL_RPATH=ON \
    -DCMAKE_EXE_LINKER_FLAGS="-Wl,-rpath-link,$sysroot/usr/lib" \
    -DCMAKE_CXX_FLAGS="-isystem $boost/include -isystem $deps/include -ffile-prefix-map=$work=." \
    -DBoost_DIR="$boost/lib/cmake/Boost-1.89.0" \
    -DCRYPTOPP_INCLUDE_DIR="$deps/include" -DCRYPTOPP_LIBRARY="$deps/lib/libcryptopp.so" \
    -DwxWidgets_CONFIG_EXECUTABLE="$deps/bin/wx-config" -DwxWidgets_ROOT_DIR="$deps" \
    -DBUILD_DAEMON=ON -DBUILD_AMULECMD=ON -DBUILD_AMULEAPI=ON -DBUILD_ED2K=ON \
    -DBUILD_MONOLITHIC=OFF -DBUILD_REMOTEGUI=OFF -DBUILD_WEBSERVER=OFF -DBUILD_TESTING=OFF \
    -DENABLE_UPNP=OFF -DENABLE_IP2COUNTRY=OFF -DENABLE_NLS=OFF -DENABLE_BFD=OFF \
    -DENABLE_CCACHE=OFF >"$work/amule-configure.log" 2>&1
grep -q 'git archival metadata: tagged release aMule 3.2.0' "$work/amule-configure.log"
cmake --build "$work/amule-out" --target amuled amuleapi amulecmd ed2k \
    -j"$jobs" >"$work/amule-build.log" 2>&1
