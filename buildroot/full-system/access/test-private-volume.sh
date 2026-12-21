#!/bin/bash
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
mkdir -m 0755 "$work/fixture"
include=()
if [[ -n ${JANSSON_PREFIX:-} ]]; then
    include=(-I"$JANSSON_PREFIX/include")
fi
for mode in regular sanitized; do
    flags=(-std=c11 -O2 -Wall -Wextra -Werror "${include[@]}")
    if [[ $mode == sanitized ]]; then
        flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie)
    fi
    "${HOSTCC:-cc}" "${flags[@]}" test-private-volume.c -o "$work/check"
    (cd "$work/fixture" && ../check)
done
