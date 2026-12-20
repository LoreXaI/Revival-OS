#!/bin/bash
# Keep the historical __FILE__ string private. Trust it only after matching the
# exact original object and use it as compiler metadata, never as an I/O path.
set -euo pipefail
umask 077
work=$1
release=6.12.119-lcd-lab-revival-direct-services
name=algif_skcipher
reference="$INCUMBENT/extra/revival/$name.ko"
expected=0f11125fa86b1162ed87dc7609e876474e1312666c5123e66d9441c907e5245f
test "$(sha256sum <"$reference" | cut -d' ' -f1)" = "$expected"
filename=$(readelf -p .rodata.str "$reference" | awk '/algif_skcipher\.c$/ {print $NF}')
[[ $filename =~ ^/[a-zA-Z0-9._/-]+/algif_skcipher[.]c$ ]]
for side in OFF ON; do
    out=$work/$side
    ext=$work/ext-$side
    stage=$work/stage-$side
    extra=$stage/lib/modules/$release/extra/revival/$name.ko
    tree=$stage/lib/modules/$release
    cp "$extra" "$ext/intree.ko"
    for variant in portable exact; do
        dest=external/$name.c
        if [[ $variant = exact ]]; then dest=$filename; fi
        make -s -j"$REVIVAL_JOBS" -C "$work/src" O="$out" M="$ext" \
            "CFLAGS_$name.o=-fmacro-prefix-map=$ext/$name.c=$dest" modules
        "${CROSS_COMPILE}strip" --strip-debug -o "$ext/$variant.ko" "$ext/$name.ko"
    done
    cmp "$ext/exact.ko" "$reference"
    for kind in stage full; do
        root=$work/$kind-$side
        cp "$ext/exact.ko" "$root/lib/modules/$release/extra/revival/$name.ko"
        depmod -b "$root" -e -F "$out/System.map" "$release" 2>"$out/depmod-exact-$kind.log"
        test ! -s "$out/depmod-exact-$kind.log"
    done
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
        -czf "$out/modules.tar.gz" -C "$stage" lib/modules
    sha256sum "$ext/"{intree,portable,exact}.ko
done
