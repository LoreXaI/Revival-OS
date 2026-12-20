#!/bin/bash
# Run from build.sh after the two external-module trials, never on a live root.
set -euo pipefail
umask 077
work=$1
release=6.12.119-lcd-lab-revival-direct-services
for side in OFF ON; do
    out=$work/$side
    stage=$work/stage-$side
    extra=$stage/lib/modules/$release/extra/revival/algif_skcipher.ko
    trial=$work/ext-$side/stripped.ko
    test ! -e "$trial"
    cp "$extra" "$trial"
    cp "$out/Module.symvers" "$out/symvers.before"
    cp "$out/modules.order" "$out/order.before"
    # Kbuild must see all modules so that modpost can resolve af_alg. Only
    # this target enables the extra in-tree object; Kconfig is unchanged.
    make -s -j"$REVIVAL_JOBS" -C "$work/src" O="$out" CONFIG_CRYPTO_USER_API_SKCIPHER=m modules
    cmp "$out/.config.requested" "$out/.config"
    cmp "$out/symvers.before" "$out/Module.symvers"
    grep -Fxq 'crypto/algif_skcipher.o' "$out/modules.order"
    grep -Fxv 'crypto/algif_skcipher.o' "$out/modules.order" | cmp "$out/order.before" -
    "${CROSS_COMPILE}strip" --strip-debug -o "$extra" "$out/crypto/algif_skcipher.ko"
    depmod -b "$stage" -e -F "$out/System.map" "$release" 2>"$out/depmod.log"
    test ! -s "$out/depmod.log"
    # Keep every module, including the two SHA-256 support modules that
    # the historical p1 profile intentionally leaves out.
    cp -a "$stage" "$work/full-$side"
    tree=$stage/lib/modules/$release
    sha_a=kernel/crypto/sha256_generic.ko
    sha_b=kernel/lib/crypto/libsha256.ko
    unlink "$tree/$sha_a"
    unlink "$tree/$sha_b"
    grep -Fxv -e "$sha_a" -e "$sha_b" "$work/full-$side/lib/modules/$release/modules.order" >"$tree/modules.order"
    depmod -b "$stage" -e -F "$out/System.map" "$release" 2>"$out/depmod-stage.log"
    test ! -s "$out/depmod-stage.log"
    python3 "$(dirname "$0")/../../../buildroot/full-system/kernel/check-raid-modules.py" "$tree"
    tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner \
        -czf "$out/modules.tar.gz" -C "$stage" lib/modules
done
