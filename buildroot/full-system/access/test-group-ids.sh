#!/bin/bash
# Host-only. JANSSON_PREFIX optionally points at a local static build.
set -euo pipefail
ulimit -c 0
cd "$(dirname "$0")"
work=$(mktemp -d)
trap 'rm -f -- "$work"/{groups,policy,primary,sftp}; rmdir "$work"' EXIT
extra=()
lib=(-ljansson)
if [[ -n ${JANSSON_PREFIX:-} ]]; then
    extra=(-I"$JANSSON_PREFIX/include")
    lib=("$JANSSON_PREFIX/lib/libjansson.a")
fi
for mode in regular sanitized; do
    flags=(-std=c11 -O2 -Wall -Wextra -Werror "${extra[@]}")
    if [[ $mode == sanitized ]]; then
        flags+=(-fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie)
    fi
    "${HOSTCC:-cc}" "${flags[@]}" test-group-ids.c -Wl,--wrap=getgrgid,--wrap=getgrnam "${lib[@]}" -lcrypto -o "$work/groups"
    "${HOSTCC:-cc}" "${flags[@]}" test-share-policy.c share-policy.c -Wl,--wrap=getgrnam_r "${lib[@]}" -o "$work/policy"
    "${HOSTCC:-cc}" "${flags[@]}" ../remote-access/test-sftp-group-ids.c share-policy.c "${lib[@]}" -lcrypto -o "$work/sftp"
    "${HOSTCC:-cc}" "${flags[@]}" test-primary-permission.c share-policy.c file-operations.c \
        -Wl,--wrap=getpwnam,--wrap=getspnam,--wrap=getgrnam_r,--wrap=getgrouplist,--wrap=getgrgid \
        "${lib[@]}" -lcrypto -o "$work/primary"
    echo "$mode"
    "$work/groups"
    "$work/policy"
    "$work/sftp"
    "$work/primary"
done
