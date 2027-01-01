#!/bin/sh
# Explicit lab-only HTTPS check. No access to a disk or a running appliance.
# Inputs: p1 ext4 file, verifier inputs, empty destination created here.
set -eu
[ "$#" = 3 ]
: "${CC:?}" "${QEMU:?}" "${ROOTFS:?}" "${LAB:?}"
umask 077
here=$(dirname "$(realpath "$0")")
image=$(realpath -e "$1")
assets=$(realpath -e "$2")
mkdir "$3"
cd "$3"
for f in /etc/ssl/certs/ca-certificates.crt /usr/lib/libcurl.so.4.8.0 /usr/lib/libcrypto.so.3 /usr/lib/libssl.so.3; do
    debugfs -R "dump $f ${f##*/}" "$image"
    test -s "${f##*/}"
    case $f in /usr/*) cmp "${f##*/}" "$ROOTFS$f" ;; esac
done
sha256sum ca-certificates.crt lib*.so.*
sed -e 's|^#define CA .*|#define CA "ca-certificates.crt"|' -e 's/int main(int argc/int entry(int argc/' "$here/smart-admin.c" > query.c
cat >> query.c <<'C'
int main(void)
{
    printf("curl %s\n",curl_version());
    if (!fetch(URL,table,MAX_DB) || !fetch(URL ".raw.asc",sig,MAX_SIG)) return 1;
    return publish(".", "probe.h", table, strlen(table)) &&
           publish(".", "probe.asc", sig, strlen(sig)) ? 0 : 2;
}
C
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -I"$LAB/rt-magnet-01/deps/include" \
    -I"$LAB/rt-bep9/upstream/arm/include" query.c -Wl,-rpath-link,"$ROOTFS/usr/lib:$ROOTFS/lib" \
    -L"$ROOTFS/usr/lib" -l:libcurl.so.4 -l:libcrypto.so.3 -o query
"$QEMU" -cpu arm926 -L "$ROOTFS" ./query
sha256sum probe.h probe.asc
"$QEMU" -cpu arm926 -L "$ROOTFS" -E LD_LIBRARY_PATH="$assets/deps/usr/lib/arm-linux-gnueabi" \
    "$assets/deps/usr/bin/gpgv" --homedir "$PWD" --keyring "$assets/smartmontools.gpg" --status-fd 1 probe.asc probe.h
mv ca-certificates.crt original-ca
echo invalid > ca-certificates.crt
rc=0
"$QEMU" -cpu arm926 -L "$ROOTFS" ./query || rc=$?
test "$rc" = 1
echo 'PASS HTTPS, ARM signature and invalid CA refusal'
