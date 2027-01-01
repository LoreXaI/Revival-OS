#!/bin/bash
# Prepare the combined guest source from the original archive. No kernel compilation.
set -euo pipefail
umask 077
[[ $# == 2 ]] || { echo "usage: $0 REPO NEW_BASE_DIR" >&2; exit 2; }
R=$(realpath -e "$1")
base=$(realpath -m "$2")
[[ $base =~ ^/tmp/[a-zA-Z0-9._/-]+$ && ! -e $base && ! -L $2 ]]
diag=$(cd "$(dirname "$0")/../.." && pwd -P)
recipe=$R/kernel/candidate-191/build.sh
apply=$R/kernel/hr-softirq-01/apply.sh
pin() { echo "$1  $2" | sha256sum --check; }
pin eb8e19d6ea5b954fbc3770688619ae40a2b1a71084ac1ae8f42ff534d14fe856 "$recipe"
pin d3ede075211698fffb9985851ce1ccb01c7dd7edf01396b66f8a0385042776df "$apply"
pin 2c11bd43d02fe9833ace700b9308c90b4a164ac8d9869c63d655e52fb5e11a47 "$diag/v3.patch"
pin 33a31bf4d6d5f919f2f843104befd2bf8f1ebc224c740fd0c25858abaaef1e21 "$diag/virtio/build.py"
mkdir "$base"
# Replay the pinned recipe through the copy of the VersatilePB configuration.
# Keep the original tar, MAC, H3 and trial checks. The final trace pin is mandatory.
versatile=da0aea5b6e0b6d62968af93788c2bab469319255c1dbda427b79514bf7f0c019
h3=e6f1dd0846f208efe38330dc95c6bc0ce3b46c450e68a847b108ae424d547d06
prefix=$(sed -e '/^kbuild()/,$d' -e "s/$h3/$versatile/" "$recipe")
guest=$base/guest
bash -c "$prefix" "$recipe" "$R/out/kernel-sources/linux-6.12.119.tar.xz" \
    "$R/out/r4-root-md/kernel/.config" "$guest" trial
pin "$versatile" "$guest/obj/.config"
bash "$apply" "$guest/src"
python3 -B "$diag/generate.py" "$guest/src" | cmp - "$diag/v3.patch"
patch -s --batch --forward --fuzz=0 -p1 -d "$guest/src" < "$diag/v3.patch"
ln -s "$guest/src" "$guest/obj/source"
echo tx > "$guest/recipe"
