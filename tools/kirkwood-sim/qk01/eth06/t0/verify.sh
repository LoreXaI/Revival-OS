#!/bin/sh
# Usage: TREE=/.../linux-6.12.119 HISTORIC=/.../historic H3=/.../H3.c sh verify.sh
# Run from the fixture directory. Replay in disposable private space.
set -eu
umask 077
: "${TREE:?missing absolute path to the historical linux tree}"
: "${HISTORIC:?missing absolute path to extracted historical fixtures}"
: "${H3:?missing path to original H3 driver}"
src=$PWD
work=$(mktemp -d "$src/replay.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export TMPDIR="$work"
cp "$H3" "$work/H3.c"
cp -R "$HISTORIC" "$work/historic"
cp causes.inc check_decode.py decode_h3.py derive.py host.py tx.c tx.py t0-host.h "$work/"
(cd "$TREE" && sha256sum -c "$src/linux-inputs.sha256")
cd "$work"
sha256sum -c "$src/historic.sha256" --quiet
patch --batch --fuzz=0 -o v3.c H3.c <"$src/t0-h3-v3.patch"
python3 -B derive.py
cmp "$src/t0-h3-v3-v4.patch" t0-h3-v3-v4.patch
cmp "$src/t0-h3-v4.patch" t0-h3-v4.patch
roundtrip() {
    patch --batch --fuzz=0 -o "$1.plus" "$1" <"$2"
    cmp T0.c "$1.plus"
    patch --batch --fuzz=0 -R -o "$1.restored" "$1.plus" <"$2"
    cmp "$1" "$1.restored"
}
roundtrip H3.c t0-h3-v4.patch
roundtrip v3.c t0-h3-v3-v4.patch
sha256sum H3.c v3.c T0.c
python3 -B host.py "$TREE"
python3 -B tx.py "$TREE"
python3 -B check_decode.py
sha256sum mock.txt
