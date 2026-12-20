#!/bin/bash
# Keep each root, kernel and module set isolated. Run one step at a time.
set -euo pipefail
umask 077
export PYTHONDONTWRITEBYTECODE=1
unset PYTHONOPTIMIZE
lab=$(realpath "${1:?lab out/}")
out=$(realpath "${2:?qualification directory}")
mode=${3:?S0 S1 X0 X1}
step=${4:?build matrix rescue rescue-rev2}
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
[[ -f $TARGET_ROOT && ! -L $TARGET_ROOT ]]
test "$(sha256sum <"$TARGET_ROOT" | cut -d' ' -f1)" = "$TARGET_SHA256" || { echo "target digest mismatch" >&2; exit 1; }
case "$step" in
    matrix) python3 -B "$recipe/$runner.py" "$lab" "$out/build" "$profile" "$@";;
    rescue|rescue-rev2)
        if [[ $step == rescue-rev2 ]]; then
            [[ $mode == S1 && $# == 1 ]] || { echo "rescue-rev2 requires S1 and the incumbent S1 rev2 p1" >&2; exit 2; }
            pin=$(dirname "$0")/../root/s1-rev2.sha256
            read -r BASE_SHA256 name < "$pin"
            [[ $name == S1.ext4 && $BASE_SHA256 =~ ^[0-9a-f]{64}$ ]]
            [[ $TARGET_SHA256 != "$BASE_SHA256" ]] || { echo "identical root" >&2; exit 1; }
            export BASE_SHA256 BASE_ROOT=$1
            [[ -f $BASE_ROOT && ! -L $BASE_ROOT ]]
            test "$(sha256sum <"$BASE_ROOT" | cut -d' ' -f1)" = "$BASE_SHA256" || { echo "incumbent digest mismatch" >&2; exit 1; }
        elif [[ $mode == S0 || $mode == S1 ]]; then
            export BASE_ROOT=$lab/r4-root-md/candidate.ext4
            export BASE_SHA256=65c00ffdad2cb00efa58563571c1eae24d9935d3dbcceafa3640c78368f345fc
        else
            export BASE_ROOT=$ROOTS/S0.ext4
            export BASE_SHA256=${1:?declared S0 SHA256}
        fi
        mkdir -p "$out/$step"
        mkdir "$out/$step/$mode"
        tmp=$(mktemp -d)
        trap 'rm -rf -- "$tmp"' EXIT
        bash "$recipe/rescue.sh" "$lab" "$tmp"
        cp -r "$tmp/rescue/." "$out/$step/$mode/"
        ;;
    *) exit 2;;
esac
