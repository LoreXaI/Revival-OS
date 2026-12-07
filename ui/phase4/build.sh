#!/bin/sh
set -eu

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    printf 'Uso: %s DIRECTORY_OUTPUT [COMPILATORE_ARMV5]\n' "$0" >&2
    exit 2
fi
here=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$1"
for tool in telemetry broker; do
    "${CC:-cc}" -std=c11 -O2 -Wall -Wextra -Werror "$here/$tool.c" -o "$1/$tool"
    if [ "$#" -eq 2 ]; then
        "$2" -std=c11 -O2 -Wall -Wextra -Werror -march=armv5te -mfloat-abi=soft -static \
            "$here/$tool.c" -o "$1/$tool-armv5"
    fi
done
