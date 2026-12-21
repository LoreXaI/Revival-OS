#!/bin/sh
set -eu
: "${CC:?}" "${JA:?}"
# Arguments: evaluator source (cf20505), evaluator source (e08), working directory.
build () {
    "$CC" -std=c11 -O2 -Wall -Wextra -Werror -static -D_FILE_OFFSET_BITS=64 \
        -I"$JA/include" "$1" watch.c -Wl,--wrap=flock "$JA/lib/libjansson.a" -o "$2"
}
build "$1" "$3/old"
build "$2" "$3/new"
