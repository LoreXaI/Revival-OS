#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Local experiment only. Each run owns a new directory.
set -euo pipefail
export LC_ALL=C SOURCE_DATE_EPOCH=1700000000
umask 077
fail() { printf 'LCD: %s\n' "$*" >&2; exit 1; }
[[ $# == 4 ]] || fail 'Uso: CC=... QEMU=... bash build.sh QCONTROL LUA BUILDROOT DESTINAZIONE_NUOVA'
kit=$(cd -- "$(dirname -- "$0")" && pwd)
root=$(cd "$kit/../../.." && pwd)
lcd="$root/buildroot/thermal-autonomy/lcd"
cross=${CC:-}
emu=${QEMU:-}
[[ $cross =~ ^/[a-zA-Z0-9._+/-]*-gcc$ ]] || fail 'CC mancante o non assoluto (atteso …-gcc)'
[[ $emu = /* && -x $emu ]] || fail 'QEMU deve indicare qemu-arm eseguibile con percorso assoluto'
for command in python3 gcc make tar patch sha256sum; do
    command -v "$command" >/dev/null || fail "Strumento mancante: $command"
done
for file in "$1" "$2" "$3"; do
    [[ -f $file && -r $file ]] || fail "Archivio mancante: $file"
done
qcontrol=$(realpath -- "$1")
lua=$(realpath -- "$2")
br=$(realpath -- "$3")
dest=$(realpath -m -- "$4")
[[ -n $4 && ! -e $4 && ! -L $4 ]] || fail 'Specificare una nuova directory di lavoro'
check() {
    [[ -r $2 ]] || fail "Input mancante: $2"
    local got
    got=$(sha256sum -- "$2")
    [[ ${got%% *} == "$1" ]] || fail "SHA-256 inatteso: $2"
}
check 75178363eaf67b0ad2089da666deebf3b76fd37aa4134b79ee3b8a83e7d7151b "$qcontrol"
check 4f18ddae154e793e46eeab727c59ef1c0c0c2b744e7b94219710d76f530629ae "$lua"
check fa79fa606387b3d485a6cfd30eb2302b2cc30775ffb668f2a1269ff4c9674b6b "$br"
prefix=${cross%gcc}
for tool in gcc gcc.br_real strip ar ranlib; do
    [[ -x $prefix$tool ]] || fail "Eseguibile mancante: $prefix$tool"
done
check ae384bb386a61a51921951ea0b3157d17dfefd1d77f73572c775710af15c5a00 "$cross"
check a6b36a7420d4cbe7e0becb4159ff27467ff37f110721e6080d8b8a00cb93a303 "$cross.br_real"
check 388b93a515fca9c9da85ad8dd7215a577d740ecc8cb4f32920b46e4dfb04069d "${prefix}strip"
check bc7933d589c67b74c9bed936381143c5098b931c5c78004e86d3c4f2f6ee277c "${prefix}ar"
check 881fce09b003c0aa4718f60f6f769769620c0a20fa7ba37f438f4ab9db6b7ec4 "${prefix}ranlib"
# Keep the N256 input manifest immutable. Reconstruct the old Lua profile
# from the installed candidate, then verify both sides against the B2 kit.
cmp "$lcd/qcontrol-a125-events.patch" "$kit/lcd-events.patch"
check 59241cc19b19e2993da7dfe26bb9260525909c0dd97004911fc0d3f15cd034e3 "$lcd/a125-monitor.lua"
check fcefc96c12ea55c06602e9be7f6cd0f78965c47ee17a7c1125f6c63abce090a7 "$kit/lcd-bbl.patch"
check 567c1211726a7325d6198d212dee808e2eb58e0b4350596bda58bebf6c716108 "$kit/lcd-cache.patch"
[[ -r $kit/outputs.sha256 ]] || fail 'Manca outputs.sha256'
sha256sum "$emu"
"$emu" --version
mkdir -- "$dest"
cd "$dest"
export TMPDIR="$PWD"
mkdir ref
# Remove only the post-B2 labels before replaying the historical experiment.
patch --batch --fuzz=0 -R -s -o b2.lua "$lcd/a125-monitor.lua" < "$kit/lcd-bbl.patch"
check ea344440d3d8c7dcb5e02343a0783447cfbd1a1aa8a3f3ace2b323f014db7895 b2.lua
cp b2.lua a125-monitor.lua
patch --batch --fuzz=0 -R -s -p4 < "$kit/lcd-cache.patch"
while read -r hash file; do
    case "$file" in
        buildroot/thermal-autonomy/lcd/a125-monitor.lua) check "$hash" a125-monitor.lua ;;
        *) check "$hash" "$root/$file" ;;
    esac
done < "$kit/inputs.sha256"
tar xf "$qcontrol" --strip-components=1 -C ref
# Keep the original application order, independent of any later package patches.
while read -r hash file; do
    case "$file" in
        buildroot/*.patch) patch --batch --fuzz=0 -s -p1 -d ref < "$root/$file" ;;
    esac
done < "$kit/inputs.sha256"
cp -a ref events
patch --batch --fuzz=0 -s -p1 -d events < "$lcd/qcontrol-a125-events.patch"
cp -a events pty
sed -i 's@^#define LCD_RUN "/run"@#define LCD_RUN "./monitor"@' pty/lcd-events.h
patch --batch --fuzz=0 -s -p4 -o a125-events.lua < "$kit/lcd-cache.patch"
cmp a125-events.lua b2.lua
patch --batch --fuzz=0 -s -o with-bbl.lua b2.lua < "$kit/lcd-bbl.patch"
cmp with-bbl.lua "$lcd/a125-monitor.lua"

tar xf "$lua"
tar xf "$br" --strip-components=3 buildroot-2025.02.20/package/lua/5.4.8
for p in 5.4.8/*.patch; do
    patch --batch --fuzz=0 -s -p1 -d lua-5.4.8 < "$p"
done
lib=lua-5.4.8/src
cp -a "$lib" lua-host
arm="-mcpu=arm926ej-s -marm -fstack-protector-strong"
luaflags="$arm -D_FORTIFY_SOURCE=1 -D_LARGEFILE_SOURCE -D_LARGEFILE64_SOURCE -D_FILE_OFFSET_BITS=64 -O2 -Wall -fPIC -DLUA_USE_POSIX -DLUA_COMPAT_5_3 -DLUA_USE_DLOPEN"
make -s -j2 -C "$lib" CC="$cross" AR="${prefix}ar rcu" RANLIB="${prefix}ranlib" \
    CFLAGS="$luaflags" BUILDMODE=dynamic PKG_VERSION=5.4.8 liblua.a
for variant in ref events pty; do
    make -s -j2 -C "$variant" CC="$cross" PKG_CONFIG=false \
        CFLAGS="-c -Os -Wall -Wextra -I../$lib $arm -fPIE" \
        LIBS_STATIC="-lpthread ../$lib/liblua.a -lm -ldl" \
        LDFLAGS="-static -Wl,-z,relro,-z,now" qcontrol-static
    "${prefix}strip" -o "qcontrol-$variant" "$variant/qcontrol-static"
    chmod 0500 "qcontrol-$variant"
done
python3 -B "$kit/period.py" qcontrol-ref qcontrol-500
sha256sum -c "$kit/outputs.sha256"

# Never invoke a monitor. Exercise the original B2 fixtures in fresh subdirectories.
mkdir host arm
gcc -O2 -Wall -Wextra -Werror -Ievents "$kit/test-events.c" -o host/check
"$cross" -mcpu=arm926ej-s -marm -Os -static -Wall -Wextra -Werror -Ievents "$kit/test-events.c" -o arm/check
make -s -j2 -C lua-host CC=gcc CFLAGS="-O2 -DLUA_USE_POSIX -DLUA_COMPAT_5_3" lua
"$cross" -mcpu=arm926ej-s -marm -Os -static "$lib/lua.c" "$lib/liblua.a" -lm -ldl -o arm/lua
for kind in host arm; do
    cp a125-events.lua "$kind/"
    printf 'Inotify + Lua (%s)\n' "$kind"
    if [[ $kind = host ]]; then
        (cd host && ./check && ../lua-host/lua -E "$kit/test-cache.lua")
    else
        (cd arm && "$emu" -cpu arm926 ./check && "$emu" -cpu arm926 ./lua -E "$kit/test-cache.lua")
    fi
done
"$PWD/lua-host/lua" -E "$kit/test-mirror.lua" with-bbl.lua
"$emu" -cpu arm926 ./arm/lua -E "$kit/test-mirror.lua" with-bbl.lua
printf 'LCD offline PASS\n'
