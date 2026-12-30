#!/bin/bash
set -euo pipefail
# Use candidate build recipe through olddefconfig. Output is a new private tree.
repo=$1
archive=$2
config=$3
root=$4
here="$repo/kernel/candidate-191"
test "$(git -C "$repo" rev-parse HEAD)" = a6c926c692ec84652811d394b080033b810ccab5
test ! -e "$root"
set -- "$archive" "$config" "$root" trial
source <(sed -n '/^export ARCH=/,/^kbuild olddefconfig$/p' "$here/build.sh")
cmp "$config" "$root/obj/.config"
