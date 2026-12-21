#!/bin/sh
# Run in a scratch directory with the assembled F25 T0.c driver.
set -eu
test "$#" = 1
export PYTHONDONTWRITEBYTECODE=1
python3 -B harness.py T0.c >test.c
"$CC" -std=gnu11 -Wall -Werror -Wno-unused-variable -Wno-unused-function -Wno-unused-const-variable -march=armv5te -marm -mfloat-abi=soft -static -O2 test.c -o test-arm
sh matrix.sh "$1"
sh perf.sh
python3 -B summarize.py "$1"
