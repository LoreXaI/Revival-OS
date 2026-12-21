#!/bin/bash
set -euo pipefail
ulimit -c 0
[[ $# == 0 || ( $# == 1 && $1 == --cost ) ]] || exit 2
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
include=()
lib=(-ljansson)
if [[ -n ${JANSSON_PREFIX:-} ]]; then
    include=(-I"$JANSSON_PREFIX/include")
    lib=("$JANSSON_PREFIX/lib/libjansson.a")
fi
for mode in regular sanitized; do
    flags=(-std=c11 -O2 -Wall -Wextra -Werror "${include[@]}")
    if [[ $mode == sanitized ]]; then
        flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie)
    fi
    "${HOSTCC:-cc}" "${flags[@]}" test-private-shares.c share-policy.c file-operations.c \
        -Wl,--wrap=getpwnam,--wrap=getspnam,--wrap=getgrnam_r,--wrap=getgrgid,--wrap=getgrnam "${lib[@]}" -lcrypto -o "$work/check"
    if [[ ${1:-} == --cost ]]; then
        printf 'fragment\tareas\tusers\tbytes\tstart_hwm_kib\tend_hwm_kib\trepeat\titerations\tcpu_ns\n'
        for part in config json; do
            for areas in 0 1 6; do
                (cd "$work" && ./check "$part" "$areas")
            done
        done
        exit 0
    fi
    (cd "$work" && ./check)
done
