#!/bin/bash
# Build the local signed verifier in a new staging directory.
set -euo pipefail
umask 077

if [[ $# != 5 ]]; then
    printf 'Usage: %s BUILDROOT TOOLCHAIN_HOST OPENSSL_USR ARCHIVES NEW_STAGING\n' "$0" >&2
    exit 2
fi
buildroot=$(realpath -e -- "$1")
toolchain=$(realpath -e -- "$2")
openssl_usr=$(realpath -e -- "$3")
archives=$(realpath -e -- "$4")
staging=$(realpath -s -- "$5")
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
compiler=$toolchain/bin/arm-linux-gcc
jobs=${REVIVAL_SWUPDATE_JOBS:-4}
version=${REVIVAL_SWUPDATE_VERSION:-2024.12.1}
[[ $jobs =~ ^[1-9][0-9]?$ ]]
[[ -x $compiler && -x $toolchain/bin/arm-linux-strip ]]
grep -Fxq 'export BR2_VERSION := 2025.02.20' "$buildroot/Makefile"
case "$version" in
    2024.12.1) swupdate_hashes=$buildroot/package/swupdate/swupdate.hash ;;
    2026.12) swupdate_hashes=$here/swupdate-release.hash ;;
    *) printf 'Unsupported SWUpdate release %s\n' "$version" >&2; exit 2 ;;
esac
mkdir -- "$staging"

unpack() {
    local package=$1 file=$2 output=$3 hashes=${4:-$buildroot/package/$1/$1.hash} hash
    hash=$(awk -v file="$file" '$1=="sha256" && $3==file {print $2}' "$hashes")
    [[ $hash =~ ^[0-9a-f]{64}$ ]]
    printf '%s  %s\n' "$hash" "$archives/$file" | sha256sum -c -
    mkdir -- "$output"
    tar -xf "$archives/$file" --strip-components=1 -C "$output"
}

unpack swupdate "swupdate-$version.tar.gz" "$staging/swupdate-source" "$swupdate_hashes"
unpack libconfig libconfig-1.7.3.tar.gz "$staging/libconfig-source"
unpack json-c json-c-0.18.tar.gz "$staging/json-c-source"
unpack libyaml yaml-0.2.5.tar.gz "$staging/yaml-source"
unpack libubootenv libubootenv-0.3.6.tar.gz "$staging/ubootenv-source"
if [[ $version == 2024.12.1 ]]; then
    for patch in "$buildroot"/package/swupdate/*.patch; do
        patch --batch -d "$staging/swupdate-source" -p1 < "$patch"
    done
fi

deps=$staging/deps
deps_usr=$deps/usr
cross=${compiler%gcc}
build_autotools() (
    cd "$1"
    shift
    CC="$compiler" AR="${cross}ar" RANLIB="${cross}ranlib" CFLAGS="-Os -fPIC" \
        ./configure --host=arm-buildroot-linux-gnueabi --prefix=/usr --enable-shared --disable-static "$@"
    make -j "$jobs"
    make DESTDIR="$deps" install
)

build_autotools "$staging/libconfig-source" --disable-cxx --disable-examples --disable-tests >"$staging/libconfig.log" 2>&1
build_autotools "$staging/yaml-source" >"$staging/yaml.log" 2>&1
cmake_arm=(
    -DCMAKE_C_COMPILER="$compiler"
    -DCMAKE_AR="${cross}ar"
    -DCMAKE_SYSTEM_NAME=Linux
    -DCMAKE_SYSTEM_PROCESSOR=arm
    -DCMAKE_INSTALL_PREFIX=/usr
    -DCMAKE_INSTALL_LIBDIR=lib
    -DCMAKE_SKIP_RPATH=ON
    -DCMAKE_POLICY_VERSION_MINIMUM=3.5
)
{
    cmake -S "$staging/json-c-source" -B "$staging/json-c-build" "${cmake_arm[@]}" \
        -DCMAKE_C_FLAGS="-Os -fPIC" -DBUILD_TESTING=OFF -DBUILD_APPS=OFF \
        -DBUILD_SHARED_LIBS=ON -DBUILD_STATIC_LIBS=OFF
    cmake --build "$staging/json-c-build" --parallel "$jobs"
    DESTDIR="$deps" cmake --install "$staging/json-c-build"
} >"$staging/json-c.log" 2>&1
{
    cmake -S "$staging/ubootenv-source" -B "$staging/ubootenv-build" "${cmake_arm[@]}" \
        -DCMAKE_C_FLAGS="-Os -I$deps_usr/include" \
        -DCMAKE_SHARED_LINKER_FLAGS="-L$deps_usr/lib"
    cmake --build "$staging/ubootenv-build" --parallel "$jobs" --target ubootenv
    install -m 0644 "$staging/ubootenv-source/src/libuboot.h" "$deps_usr/include/"
    cp -a -- "$staging"/ubootenv-build/src/libubootenv.so* "$deps_usr/lib/"
} >"$staging/ubootenv.log" 2>&1

# Expose only OpenSSL from the separate Buildroot provider. Its other linker
# scripts belong to a different sysroot than the compiler selected above.
ssl_only=$staging/ssl-only
mkdir -p "$ssl_only/include" "$ssl_only/lib"
ln -s -- "$openssl_usr/include/openssl" "$ssl_only/include/openssl"
for library in libcrypto.so libcrypto.so.3 libssl.so libssl.so.3; do
    [[ -f $openssl_usr/lib/$library ]]
    ln -s -- "$openssl_usr/lib/$library" "$ssl_only/lib/$library"
done
export HAVE_LIBSSL=y HAVE_LIBCRYPTO=y HAVE_LIBCONFIG=y
export HAVE_ZLIB=n HAVE_LUA=n HAVE_LIBMTD=n HAVE_LIBUBOOTENV=n
source_tree=$staging/swupdate-source
cp -- "$here/minimal.config" "$source_tree/.config"
make -C "$source_tree" olddefconfig >"$staging/swupdate-kconfig.log" 2>&1
for option in SSL_IMPL_OPENSSL SIGNED_IMAGES HASH_VERIFY SIGALG_RAWRSA LIBCONFIG BOOTLOADER_DEFAULT_NONE; do
    grep -Fxq "CONFIG_$option=y" "$source_tree/.config"
done
if grep -Eq '^CONFIG_(RAW|ARCHIVE|MTD|SCRIPTS|LUA|WEBSERVER|SURICATTA|DOWNLOAD|UBOOT|SIGALG_CMS)=y$' "$source_tree/.config"; then
    printf 'Unexpected SWUpdate handler or transport enabled\n' >&2
    exit 1
fi
make -C "$source_tree" -j "$jobs" CC="$compiler" LD="$compiler" CROSS_COMPILE="$cross" SKIP_STRIP=y \
    "SWU_VER=$version (Buildroot 2025.02.20)" \
    "CONFIG_EXTRA_CFLAGS=-Os -I$deps_usr/include -I$ssl_only/include" \
    "CONFIG_EXTRA_LDFLAGS=-L$deps_usr/lib -L$ssl_only/lib -Wl,-rpath-link,$deps_usr/lib -Wl,-rpath-link,$ssl_only/lib" \
    >"$staging/swupdate-build.log" 2>&1

runtime=$staging/runtime
install -d -m 0755 "$runtime/bin" "$runtime/lib"
install -m 0755 "$source_tree/swupdate" "$runtime/bin/swupdate"
for library in libconfig.so.11 libjson-c.so.5 libubootenv.so.0 libyaml-0.so.2; do
    install -m 0644 "$deps_usr/lib/$library" "$runtime/lib/$library"
done
install -m 0644 "$ssl_only/lib/libcrypto.so.3" "$runtime/lib/libcrypto.so.3"
"$toolchain/bin/arm-linux-strip" --strip-unneeded "$runtime/bin/swupdate" \
    "$runtime/lib/libconfig.so.11" "$runtime/lib/libcrypto.so.3" "$runtime/lib/libjson-c.so.5" \
    "$runtime/lib/libubootenv.so.0" "$runtime/lib/libyaml-0.so.2"
cp -- "$source_tree/.config" "$runtime/swupdate.config"
(
    cd "$runtime"
    readelf -A -l -d bin/swupdate lib/*.so* > ELF.txt
    if grep -Eq '\((RPATH|RUNPATH)\)' ELF.txt; then
        printf 'Unexpected runtime search path\n' >&2
        exit 1
    fi
    sha256sum bin/swupdate lib/*.so* swupdate.config > SHA256SUMS
)
printf '%s\n' "$runtime"
