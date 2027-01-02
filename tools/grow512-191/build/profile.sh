#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Apply only to a disposable H3 source tree, before Kbuild.
set -euo pipefail
patches=$(realpath -e "$(dirname "$0")/../../../kernel/grow512-191")
src=$1
out=$2
case "${GROW_PROFILE-E256-M16}" in
    G512|E256-M16) ;;
    *) echo "Unsupported GROW_PROFILE" >&2; exit 2 ;;
esac
pin() { echo "$1  $2" | sha256sum --check -; }
pin 415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147 "$src/mm/readahead.c"
pin 67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5 "$src/include/linux/fs.h"
pin f05ef1386bb5d24b6fcb59bf2bf3dd7fe78e449df05e6266f9d704463b4aa2eb "$src/mm/fadvise.c"
pin 08ccdc9a5d92f95678966b2bb2cf433a0e9936edf4267929c474e54f24cb6616 "$patches/grow512.patch"
patch --batch --forward --fuzz=0 -p1 -d "$src" < "$patches/grow512.patch"
pin 24098c65c64b1806d030283ae55d01679f986da3b61c9c47dff6a5fc217e9def "$src/mm/readahead.c"
sha256sum "$patches/grow512.patch" > "$out/patch.sha256"
if [[ ${GROW_PROFILE-E256-M16} == E256-M16 ]]; then
    pin 8613ab9758b9ad1a82442fd40146c19b71ecc2bf10493716c92e4bbd4ccf6d1c "$patches/e256-m16.patch"
    patch --batch --forward --fuzz=0 -p1 -d "$src" < "$patches/e256-m16.patch"
    pin bbdfa329a59a22837a0883a230870dbc50c900f33958b9ded2f003b8f7c1c269 "$src/mm/readahead.c"
    sha256sum "$patches/e256-m16.patch" > "$out/e256.sha256"
fi
