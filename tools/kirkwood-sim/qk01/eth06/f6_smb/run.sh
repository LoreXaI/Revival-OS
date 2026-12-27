#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# No network, root mount, guest service, installed file or CESA required.
set -euo pipefail
umask 077
ulimit -c 0
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT REVIVAL_CCM_LAB REVIVAL_SMB_S1_TRACE F6_FAILURE
: "${HEADERS:?}" "${CC:?}" "${QEMU:?}"
here=$(cd "$(dirname "$0")" && pwd)
repo=$(git -C "$here" rev-parse --show-toplevel)
image=$(realpath -e -- "$1")
mkdir "$2"
cd "$2"
export TMPDIR="$PWD"
printf '%s  %s\n' a9cf1df48ca2af6a825d6978c428bae9782f5e3a16b74cbb183eabb4be098b21 "$image" | sha256sum --quiet -c -
git -C "$repo" archive 8caabe228351774008f58f93c66f67821f08e9f4 \
    buildroot/full-system/{smb-read-only.conf,samba-s1} tools/smb-s1 | tar xf -
patch -sp1 --batch --fuzz=0 < "$here/../../mem02/samba/direct/s1-direct.patch"
patch -sp1 --batch --fuzz=0 < "$here/../../mem03/socket/both.patch"
(cd "$HEADERS" && sha256sum --quiet -c "$TMPDIR/tools/smb-s1/headers.sha256")
src=buildroot/full-system/samba-s1
cp -r "$src" original
cp buildroot/full-system/smb-read-only.conf 8192.conf
patch -sp1 --batch --fuzz=0 < "$repo/wiki/docs/testing/evidence/eth06/turn84-v1/read-1024.patch"
cp buildroot/full-system/smb-read-only.conf 1024.conf
patch -sp1 --batch --fuzz=0 < "$here/iov.patch"
sha256sum --quiet -c <<'PINS'
e86e49428ae46003c5054bfeca146993f108cfdcf442985b7149d443cacc924f  original/tx.c
12bf82aae2165b1446a276f6dc22bdfb4d05d6eca9ae6dc846244417a4c36fd4  original/tx.h
f1d427e0631d05ad2ff4119c1eaa968636c6424aa4915a20b3b9dc691af34c79  original/abi.h
33697e79540c58c05ff745cdb33dcd9b45b7aad2dbc6e69b557ef12f99bf7c8e  original/bridge.c
cc29e4da3c8b9281e09acf41b15720e70bfedede147559fe606b1d1f773f3d1e  original/format.h
feef28dacd226ea967b27cb941f90f611e89c25033e4133380b4ebefae8c10f5  buildroot/full-system/samba-s1/tx.c
9284e97271696bad8216fbe21da5aa9e1a7c9e1c1724c1a5f8c9e513ce9885d2  buildroot/full-system/samba-s1/tx.h
b9922de9845e861bb8856266f6cadcb72f7a7dfec91b49655ebe72aabd1c980b  8192.conf
a13cfbd35dddc46475a06b4c20a664a891f2ab2ce44178b46dc3020fa1fad42d  1024.conf
PINS
root=$PWD/root
lib=$root/usr/lib
mkdir -p root/usr root/run/{revival-smb,sys01-proof} twin target trace isolated
for tree in /usr/lib /lib; do
    debugfs -R "rdump $tree $root$(dirname "$tree")" "$image" >>extract.log 2>&1
done
g=/usr/lib/revival/samba-cesa/libgnutls.so.30
(cd root && sha256sum --quiet -c <<'PINS'
6da01d2a6bac1c2646c1d00fa6007a8ea883f51b7c3cd4ddab22b42ce6b449e4  usr/lib/revival/samba-cesa/libgnutls.so.30
1daa3b8a7dc50a3f2ccb391d99de44c898f4b5eef7b65a4f7a20579868e180f8  usr/lib/libnettle.so.8.10
0b0b5db34845c59d5842d41d644572bedae8e763a594e7512b360d47bce50bd7  usr/lib/samba/libcli-smb-common-private-samba.so
7e680214b3b5cce273c1314e0d0f0ef6524791a2b12a40b7f29d85b5be0244b3  usr/lib/revival/samba-s1/tx.so
PINS
)
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -pthread -Wl,-z,now,-z,relro)
libs=(-L"$lib/revival/samba-cesa" -L"$lib" -L"$lib/samba"
      -Wl,-rpath-link,"$lib:$lib/samba:$root/lib" -l:libgnutls.so.30 -l:libnettle.so.8 -ldl)
sed '/^int main(void)/,$d' tools/smb-s1/shapes.c >tools/smb-s1/roundtrip.h
for name in shapes abort boundaries; do
    file=tools/smb-s1/$name.c
    if [[ $name == boundaries ]]; then file=$here/boundaries.c; fi
    "$CC" "${flags[@]}" -Ioriginal -Itools/smb-s1 "$file" \
        -l:libcli-smb-common-private-samba.so "${libs[@]}" -o "$name"
done
debugfs -R "dump /usr/libexec/revival/samba-s1/smbd $PWD/smbd-original" "$image" >>extract.log 2>&1
stage=$root/run/sys01-proof/isolated-tx.so
check_loader() {
    timeout 15 "$QEMU" -cpu arm926 -L "$root" -E LD_TRACE_LOADED_OBJECTS=1 \
        ./isolated/smbd >"$1.libs"
    ! grep -q 'not found' "$1.libs" || return 1
    [[ $(grep -c '/run/sys01-proof/isolated-tx.so ' "$1.libs") == 1 ]]
    [[ $(grep -c 'libgnutls.so.30 ' "$1.libs") == 1 ]]
    grep -Fq "$g " "$1.libs"
    timeout 15 "$QEMU" -cpu arm926 -L "$root" -E REVIVAL_CCM_LAB=afalg ./isolated/smbd --version |
        grep -Fx 'Version 4.22.11'
}
for m in direct120 iov120 iov132 first128; do
    base=$src
    def=("-DF6_${m^^}")
    if [[ $m == direct120 ]]; then base=original; def=(); fi
    dso=("${flags[@]}" -fPIC -shared -Wl,-z,defs,--version-script="$base/exports.map"
         "${def[@]}" "$base/bridge.c" "$base/tx.c")
    "$CC" "${dso[@]}" "${libs[@]}" -s -o tx.so
    mv tx.so "target/$m.so"
    if [[ $m == direct120 ]]; then cmp target/direct120.so "$lib/revival/samba-s1/tx.so"; fi
    "$CC" "${dso[@]}" -DF6_TEST_ONLY "$here/host_only.c" \
        -Wl,--wrap=bind,--wrap=accept4,--wrap=sendmsg,--wrap=recv "${libs[@]}" -o "twin/$m.so"
    python3 -B "$here/stage.py" "$m"
    cp "isolated/$m.so" "$stage"
    check_loader "$m"
    cmp "$stage" "isolated/$m.so"
    for test in fallback shapes boundaries decline send_eintr sndbuf accept_ecb recv_eintr; do
        kind=twin
        trace=$root/run/revival-smb/s1.csv
        prog=abort
        case "$test" in
            fallback) kind=isolated; trace=$root/run/sys01-proof/s1.csv; prog=boundaries ;;
            boundaries|decline) prog=boundaries ;;
            shapes) prog=shapes ;;
        esac
        : >"$trace"
        timeout 90 "$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib:/usr/lib/samba:/lib \
            -E "LD_PRELOAD=$PWD/$kind/$m.so:$g" -E REVIVAL_CCM_LAB=afalg \
            -E REVIVAL_SMB_S1_TRACE=1 -E "F6_FAILURE=$test" "./$prog" 2>"trace/$m-$test.events"
        cp "$trace" "trace/$m-$test.csv"
        echo "$m $test"
    done
done
cp isolated/direct120.so "$stage"
check_loader rollback
cmp "$stage" isolated/direct120.so
cmp "$lib/revival/samba-s1/tx.so" target/direct120.so
# Re-open the recovered module and ensure logging is opt-in.
: > "$root/run/sys01-proof/s1.csv"
timeout 90 "$QEMU" -cpu arm926 -L "$root" -E LD_LIBRARY_PATH=/usr/lib:/usr/lib/samba:/lib \
    -E "LD_PRELOAD=/run/sys01-proof/isolated-tx.so:$g" -E REVIVAL_CCM_LAB=afalg ./boundaries
test ! -s "$root/run/sys01-proof/s1.csv"
rm "$stage"
python3 -B "$here/check.py" "$PWD" > results.json
sha256sum isolated/* target/*.so twin/*.so *.conf *.libs trace/* results.json >SHA256SUMS
