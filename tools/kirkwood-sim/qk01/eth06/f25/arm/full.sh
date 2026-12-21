set -eu
[ "$#" = 1 ]
dest=$1
mkdir "$dest"
python3 -B harness.py T0.c >test.c
printf '%s\n' '#define main functional_main' '#include "test.c"' '#undef main' '#include "full.h"' >full.c
"$CC" -std=gnu11 -Wall -Werror -Wno-unused-variable -Wno-unused-function -Wno-unused-const-variable -march=armv5te -marm -mfloat-abi=soft -static -O2 full.c -o test-full
for round in 0 1 2 3 4 5; do
  set -- 32768 65536 131072 262144
  case $round in 1|3|5) set -- 262144 131072 65536 32768;; esac
  for cap in "$@"; do
    for ring in 0 1; do
      "$QEMU" -cpu arm926 ./test-full "$cap" "$ring" 0 >>"$dest/clock.csv"
    done
  done
done
