#!/bin/bash
set -euo pipefail
here=$(dirname "$(realpath -e "$0")")
root=$1
if [ "$2" = guest ]; then
    (. "$here/../env.sh"; bash "$here/../guest-stage.sh" "$K" "$root")
else
    bash "$here/../stage.sh" "$L/hr-softirq-01/a/base" "$K" "$root"
fi
patch --batch --forward --fuzz=0 -p1 -d "$root/src" <"$K/tools/kirkwood-sim/asym01/convergence/nfs/RX-EXT4.patch"
