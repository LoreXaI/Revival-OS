#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# No network, root mount, guest kernel or CESA needed. Use a disposable output.
set -euo pipefail
export LC_ALL=C
unset LD_LIBRARY_PATH LD_PRELOAD LD_AUDIT REVIVAL_CCM_LAB REVIVAL_CCM_TRACE REVIVAL_SMB_S1_TRACE ABI_FIXTURE
: "${HEADERS:?target headers}" "${CC:?ARM926 gcc}" "${QEMU:?qemu-arm}" "${PATCHELF:?Buildroot patchelf}"
[[ $# == 2 && $2 = /* && $HEADERS = /* && $CC = /* && $QEMU = /* && $PATCHELF = /* ]]
umask 077
image=$(realpath -e -- "$1")
tests=$(cd "$(dirname "$0")" && pwd)
src=$tests/../../buildroot/full-system/samba-s1
mkdir "$2"
cd "$2"
mkdir tmp root root/usr
export TMPDIR="$PWD/tmp"
root="$PWD/root"
case "$(sha256sum <"$image" | cut -d' ' -f1)" in
    48097b28ac2c99a0235a6b77abfc74c9e09e283bdfa04b58df4385eb1fbf0272) echo "RC-INT-01 S0 verified" ;;
    f35602483a5360ba38b09661183f7a4dd1b6b21a3b4133827628c6d3233998c2) echo "r5 S0 verified" ;;
    *) echo "Unexpected S0 image" >&2; exit 1 ;;
esac
(cd "$HEADERS" && sha256sum -c "$tests/headers.sha256")
for dir in /usr/lib /lib; do
    debugfs -R "rdump $dir $root$(dirname "$dir")" "$image" >tmp/dump.log 2>&1
done
for file in /usr/sbin/{smbd,revival-smb-read-only,revival-discovery} /usr/libexec/revival/samba-cesa/smbd \
            /usr/share/revival/samba-cesa/SHA256SUMS; do
    mkdir -p "$root$(dirname "$file")"
    debugfs -R "dump $file $root$file" "$image"
    test -s "$root$file"
done
chmod 755 "$root"/usr/{sbin/*,libexec/revival/samba-cesa/smbd}
(cd "$root" && sha256sum -c usr/share/revival/samba-cesa/SHA256SUMS)
install_s1=(python3 -B "$src/install.py" "$root" "$CC" "$PATCHELF" --headers "$HEADERS")
"${install_s1[@]}" --overlay "$PWD/overlay" >overlay.sha256
(cd overlay && sha256sum -c ../overlay.sha256)
# Fail closed on an unreviewed private object and on an existing destination.
if "${install_s1[@]}" --overlay "$PWD/overlay" 2>tmp/collision; then exit 1; fi
grep -q FileExistsError tmp/collision
base="$root/usr/libexec/revival/samba-cesa/smbd"
mv "$base" tmp/base
cp tmp/base "$base"
printf '\x00' >>"$base"
if "${install_s1[@]}" --overlay "$PWD/refused" 2>tmp/changed; then exit 1; fi
grep -q 'unreviewed S0 ABI' tmp/changed
[[ ! -e refused ]]
mv tmp/base "$base"
# Normal build path after the service scripts and discovery probe were installed.
cp overlay/usr/sbin/* "$root/usr/sbin/"
probe=usr/libexec/revival/discovery-smb-listening
[[ -x overlay/$probe ]]
install -m 755 "overlay/$probe" "$root/$probe"
"${install_s1[@]}" >normal.sha256
(cd root && sha256sum -c ../overlay.sha256 &&
    sha256sum -c usr/share/revival/samba-{cesa,s1}/SHA256SUMS)
python3 -B "$tests/service.py" "$root" >service.txt
run=(timeout 60 "$QEMU" -cpu arm926 -L "$root")
s0=$root/usr/libexec/revival/samba-cesa/smbd
s1=$root/usr/libexec/revival/samba-s1/smbd
for variant in s0 s1 s0; do
    "${run[@]}" -E LD_TRACE_LOADED_OBJECTS=1 "${!variant}" >"tmp/$variant.libs"
    if grep -q 'not found' "tmp/$variant.libs"; then exit 1; fi
    [[ $(grep -c 'libgnutls.so.30' "tmp/$variant.libs") == 1 ]]
    grep -Fq '/usr/lib/revival/samba-cesa/libgnutls.so.30 ' "tmp/$variant.libs"
    "${run[@]}" -E REVIVAL_CCM_LAB=afalg -E LD_DEBUG=bindings "${!variant}" --version \
        2>"tmp/$variant.bindings" | grep -Fx 'Version 4.22.11'
done
if grep -Fq 'samba-s1/' tmp/s0.libs; then exit 1; fi
grep -Fq '/usr/lib/revival/samba-s1/tx.so ' tmp/s1.libs
grep -E 'binding file .*: normal symbol .*(smb2_signing_encrypt_pdu|gnutls_aead_cipher_encryptv2)' \
    tmp/s1.bindings | sed -E 's/^.*binding file /binding file /' >bindings.txt
flags=(-std=gnu11 -O2 -Wall -Wextra -Werror -fstack-protector-strong -D_FORTIFY_SOURCE=2
       -I"$HEADERS" -I"$src" -pthread -Wl,-z,now,-z,relro)
lib=$root/usr/lib
libs=(-L"$lib/revival/samba-cesa" -L"$lib" -L"$lib/samba"
      -Wl,-rpath-link,"$lib:$lib/samba:$root/lib" -l:libgnutls.so.30 -l:libnettle.so.8 -ldl)
for target in tx bridge; do
    "$CC" "${flags[@]}" -fPIC -fstack-usage -c "$src/$target.c" -o "$target.o"
done
gcc "${flags[@]}" -fsanitize=address,undefined -fno-sanitize-recover=all -no-pie \
    "$tests/test.c" -l:libnettle.so.8 -o host
"$CC" "${flags[@]}" "$tests/test.c" "-L$lib" "-Wl,-rpath-link,$lib:$root/lib" -l:libnettle.so.8 -o arm
echo 'target,provider,batch_B,known_answers,differentials,declines,aborts,changed_before_cancel_B,discarded_B,peer_verified_B,workspace_B,pair_B' >checks.csv
timeout 60 ./host nettle >host.csv 2>>checks.csv
timeout 60 ./host host-aesni >host-afalg.csv 2>>checks.csv
timeout 60 ./host accept-errors >accept-errors.csv
"${run[@]}" ./arm nettle >arm.csv 2>>checks.csv
cmp arm.csv host.csv
diff -u <(cut -d, -f1-15 host.csv) <(cut -d, -f1-15 host-afalg.csv)
"$CC" "${flags[@]}" -DOFFLINE_CHECKS -fPIC -shared -Wl,-z,defs,--version-script="$src/exports.map" \
    "$src/bridge.c" "$tests/fixture.c" "${libs[@]}" -o "$lib/fixture.so"
for name in shapes abort; do
    "$CC" "${flags[@]}" "$tests/$name.c" -l:libcli-smb-common-private-samba.so "${libs[@]}" -o "$name"
    "$PATCHELF" --add-needed /usr/lib/revival/samba-cesa/libgnutls.so.30 "$name"
    cp "$name" "$name-fixture"
    "$PATCHELF" --add-needed /usr/lib/fixture.so "$name-fixture"
    cp "$name" "$name-s1"
    "$PATCHELF" --add-needed /usr/lib/revival/samba-s1/tx.so "$name-s1"
done
mkdir -p "$root/run/revival-smb"
trace=$root/run/revival-smb/s1.csv
touch "$trace"
chmod 600 "$trace"
for mode in regular fixture nomem abort; do
    name=shapes-fixture
    if [[ $mode == regular ]]; then name=shapes-s1; fi
    if [[ $mode == abort ]]; then name=abort-fixture; fi
    : > "$trace"
    "${run[@]}" -E LD_LIBRARY_PATH=/usr/lib:/usr/lib/samba:/lib -E REVIVAL_CCM_LAB=afalg \
        -E REVIVAL_SMB_S1_TRACE=1 -E "ABI_FIXTURE=$mode" "./$name"
    cp "$trace" "$mode.csv"
done
# No logging in the normal profile. Both S0 and S1 authenticate every vector.
: > "$trace"
for name in shapes shapes-s1; do
    "${run[@]}" -E LD_LIBRARY_PATH=/usr/lib:/usr/lib/samba:/lib -E REVIVAL_CCM_LAB=afalg "./$name"
    test ! -s "$trace"
done
sed -E 's#^.*/(bridge|tx)\.c:#\1.c:#' bridge.su tx.su >stack.tsv
python3 -B "$tests/check.py" "$PWD" --socket --direct
sha256sum bindings.txt overlay.sha256 checks.csv host.csv host-afalg.csv arm.csv regular.csv fixture.csv \
    nomem.csv abort.csv accept-errors.csv service.txt stack.tsv >results.sha256
