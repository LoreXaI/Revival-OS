#!/bin/sh
set -eu
[ "$#" -eq 2 ] || exit 2
case "$2" in /*) ;; *) exit 2 ;; esac
case "$1" in
 fixture) mode=-DCENSUS_TEST ;;
 device) mode= ;;
 *) exit 2 ;;
esac
: "${CC:=cc}"
"$CC" -std=c11 -O2 -Wall -Wextra -Werror -pedantic \
    -D_FORTIFY_SOURCE=2 -fstack-protector-strong \
    -fno-common -ffunction-sections -fdata-sections -Wl,--gc-sections \
    $mode ${CPPFLAGS:-} main.c worker.c -o "$2" ${LDFLAGS:-}
