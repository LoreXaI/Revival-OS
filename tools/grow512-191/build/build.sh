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
# Preserve the stock recipe and apply the selected profile before Kbuild.
exec bash -c "$(sed '/^opt=(/i\
bash "$repo/tools/grow512-191/build/profile.sh" "$root/src" "$root"
' "$recipe")" "$recipe" "$1" "$2" "$3" trial
