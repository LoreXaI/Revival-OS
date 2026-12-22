#!/bin/bash
set -eu
: "${CC_ARM:?}"
here=$(cd "$(dirname "$0")" && pwd)
patch --batch --fuzz=0 -s -o revival-discovery "$here/../../../buildroot/full-system/discovery/revival-discovery" "$here/helper.patch"
for compiler in gcc "$CC_ARM"; do
    arch=host
    [ "$compiler" = gcc ] || arch=arm
    for fixture in yes no; do
        args=()
        suffix=""
        if [ "$fixture" = yes ]; then args+=('-DTEST_ROOT="."'); suffix=.fixture; fi
        "$compiler" -std=c11 -Os -Wall -Wextra -Werror -s "${args[@]}" "$here/discovery-smb-listening.c" -o discovery-smb-listening.$arch$suffix
    done
done
