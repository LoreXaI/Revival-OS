#!/bin/sh
set -eu
cd "$(dirname "$0")"
gcc -O2 -Wall -Wextra -Werror -fPIC -shared -o timeline.so timeline.c -ldl
