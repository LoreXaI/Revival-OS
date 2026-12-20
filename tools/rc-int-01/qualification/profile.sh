#!/bin/bash
# Keep each root, kernel and module set isolated. Run one step at a time.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
lab=$(realpath "${1:?lab out/}")
out=$(realpath "${2:?qualification directory}")
mode=${3:?S0 S1 X0 X1}
step=${4:?build matrix rescue}
shift 4
recipe=$out/adapter/tools/async-tx-dma/md
(cd "$recipe"; sha256sum --quiet -c files.sha256)
case "$mode" in
    S0|S1) profile=BASE; builder=base; runner=base;;
    X0) profile=OFF; builder=build; runner=matrix;;
    X1) profile=ON; builder=build; runner=matrix;;
    *) exit 2;;
esac
if test "$step" = build; then
    bash "$recipe/$builder.sh" "$lab" "$out/build" "$profile" "${1:?patched source}"
    exit
fi
export TARGET_ROOT=${ROOTS:?directory of p1 images}/$mode.ext4
export TARGET_SHA256=${1:?declared SHA256}
shift
test "$(sha256sum "$TARGET_ROOT" | cut -d' ' -f1)" = "$TARGET_SHA256"
case "$step" in
    matrix) python3 -B "$recipe/$runner.py" "$lab" "$out/build" "$profile" "$@";;
    rescue)
        if [[ $mode == S0 || $mode == S1 ]]; then
            export BASE_ROOT=$lab/r4-root-md/candidate.ext4
            export BASE_SHA256=65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc
        else
            export BASE_ROOT=$ROOTS/S0.ext4
            export BASE_SHA256=${1:?declared S0 SHA256}
        fi
        test ! -e "$out/rescue/$mode"
        mkdir -p "$out/rescue"
        tmp=$(mktemp -d)
        trap 'rm -rf -- "$tmp"' EXIT
        bash "$recipe/rescue.sh" "$lab" "$tmp"
        cp -r "$tmp/rescue" "$out/rescue/$mode"
        ;;
    *) exit 2;;
esac
