#!/bin/sh
# Offline laboratory staging only. The destination must be a new root overlay.
set -eu
[ "$#" = 2 ] || exit 2
src=$(realpath -e "$1")
dest=$(realpath -e "$2")
[ "$dest" != / ] && [ -d "$dest" ] || exit 2
cd "$src"
sha256sum -c - <<'SUM'
1fe5f33a2b3a0808bfb7d78ad8f71c6b7fe8fe59d20bee5164077384efc407e0  smartmontools.gpg
8055e14cafdab31a6c4e9ccf1b6da97e0973e268d0aa76424f396b553d5255f0  smartmontools.gpg.expires
ddaa4a9de5c2fd7323a6ba6ffbfd27e41f7cd69c51479d965bc8b1eda817537f  deps/usr/bin/gpgv
40f8fb1ea5c842526aafaf61fa66b5fccb7e448f8a6b8b55e47a4f424120021b  deps/usr/lib/arm-linux-gnueabi/libbz2.so.1.0
710f16cff92f6a3f8f8c4a7afcb43af4036bac98944a1c2029ed95496acfb0d2  deps/usr/lib/arm-linux-gnueabi/libgcrypt.so.20
02690b8bd6f341b083b1860bc5a41b56d748b3b2d88d7fa2b2c183b3e3408d69  deps/usr/lib/arm-linux-gnueabi/libgpg-error.so.0
SUM
for path in bin/gpgv lib/libbz2.so.1.0 lib/libgcrypt.so.20 lib/libgpg-error.so.0 share/revival/smartmontools.gpg share/revival/smartmontools.gpg.expires; do
    test ! -e "$dest/usr/$path" && test ! -L "$dest/usr/$path" || exit 1
done
install -Dm755 deps/usr/bin/gpgv "$dest/usr/bin/gpgv"
for soname in libbz2.so.1.0 libgcrypt.so.20 libgpg-error.so.0; do
    install -Dm755 "deps/usr/lib/arm-linux-gnueabi/$soname" "$dest/usr/lib/$soname"
done
for name in smartmontools.gpg smartmontools.gpg.expires; do
    install -Dm644 "$name" "$dest/usr/share/revival/$name"
done
for pkg in gpgv libbz2-1.0 libgcrypt20 libgpg-error0; do
    install -Dm644 "deps/usr/share/doc/$pkg/copyright" "$dest/usr/share/doc/$pkg/copyright"
done
