#!/bin/sh
set -eu

if [ "$#" -ne 3 ]; then
    printf 'Usage: %s WORK SDK PAYLOAD\n' "$0" >&2
    exit 2
fi

work=$(realpath -e -- "$1")
sdk=$(realpath -e -- "$2")
payload=$3
script_dir=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
umask 022
mkdir -- "$payload"
mkdir -- "$payload/bin" "$payload/lib" "$payload/share" "$payload/licenses"

for name in amuled amulecmd ed2k; do
    install -m 0755 "$work/amule-out/src/$name" "$payload/bin/$name"
done
install -m 0755 "$work/amule-out/src/webapi/amuleapi" "$payload/bin/amuleapi"

for name in libcryptopp.so.8 libwx_baseu-3.2.so.0 libwx_baseu_net-3.2.so.0; do
    install -m 0644 "$work/deps/lib/$name" "$payload/lib/$name"
done

for file in "$payload"/bin/* "$payload"/lib/*; do
    "$sdk/bin/arm-linux-strip" --strip-unneeded "$file"
    readelf -h "$file" | grep -Eq 'Machine:[[:space:]]+ARM$'
    readelf -h "$file" | grep -Eq 'Flags:.*Version5 EABI, soft-float ABI'
    readelf -A "$file" | grep -Eq 'Tag_CPU_arch: v5TEJ?$'
done

amule=$work/amule-3.2.0
wx=$work/wxWidgets-3.2.12
"$script_dir/web/stage.sh" "$amule" "$payload/share/amuleapi-static"
install -m 0644 "$amule/LICENSE.md" "$payload/licenses/amule-LICENSE.md"
install -m 0644 "$amule/docs/COPYING" "$payload/licenses/amule-COPYING"
install -m 0644 "$work/boost_1_89_0/LICENSE_1_0.txt" "$payload/licenses/Boost-LICENSE.txt"
install -m 0644 "$work/cryptopp-CRYPTOPP_8_9_0/License.txt" "$payload/licenses/CryptoPP-LICENSE.txt"
install -m 0644 "$wx/docs/licence.txt" "$payload/licenses/wxWidgets-LICENSE.txt"
install -m 0644 "$wx/docs/lgpl.txt" "$payload/licenses/wxWidgets-LGPL.txt"
install -m 0644 "$wx/3rdparty/pcre/LICENCE" "$payload/licenses/PCRE-LICENSE.txt"
chmod -R u=rwX,go=rX "$payload/share"
test -z "$(find "$payload" -type l -print -quit)"
