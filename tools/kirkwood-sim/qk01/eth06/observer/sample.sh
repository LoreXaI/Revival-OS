#!/bin/sh
# QK synthetic subset. No system inputs.
set -eu
while IFS= read -r cmd; do
    case "$cmd" in
        H|I) ;;
        Q) exit 0 ;;
        *) exit 2 ;;
    esac
    ok=yes
    test "$(awk 'NR==1 {print $1}' f0)" = 50 || ok=no
    if test "$cmd" = H; then
        for f in f1 f2 f3 f4 f5 f6 f7 f8 f9 f10 f11; do
            test "$(cat "$f")" = idle || ok=no
        done
        found=no
        for fd in fd/*; do
            if test "$(readlink "$fd" 2>/dev/null || :)" = 'socket:[1234]'; then found=yes; break; fi
        done
        test "$found" = yes || ok=no
    fi
    if test "$ok" = yes; then echo 'OBS OK'; else echo 'OBS FAIL'; fi
done
exit 6
