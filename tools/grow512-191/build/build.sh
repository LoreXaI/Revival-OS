#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Fresh Kirkwood build. Use a distinct directory for every invocation.
set -euo pipefail
umask 077
repo=$(realpath -e "$(dirname "$0")/../../..")
recipe=$repo/kernel/candidate-191/build.sh
echo "eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856  $recipe" | sha256sum --check
(cd "$repo"
    while read -r p; do sha256sum "$p"; done <kernel/patches/6.12/series |
        sha256sum --check <(echo "a17c9b3e028c7d28eb0f192bce5aef8bde1145b9fbbd3a26236d642e0b5023db  -")
)
export GROW_PATCH="$repo/kernel/grow512-191/grow512.patch"
# Preserve the stock recipe and its pins. Insert the sole delta before Kbuild.
exec bash -c "$(sed '/^opt=(/i\
pin 415f9bad3f240660c62eb7add90a77862431bdda54dc3c4512a36c68f2bda147 "$root/src/mm/readahead.c"\
pin 67f98e7975d80b6eb526b40e71ea26962e7e05278d9f2637dfb641dea7d52db5 "$root/src/include/linux/fs.h"\
apply_patch < "$GROW_PATCH"\
sha256sum "$GROW_PATCH" > "$root/patch.sha256"
' "$recipe")" "$recipe" "$1" "$2" "$3" trial
