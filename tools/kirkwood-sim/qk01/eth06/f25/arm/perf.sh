set -eu
python3 -B harness.py T0.c >test.c
echo '#define main functional_main' >bench.c
echo '#include "test.c"' >>bench.c
echo '#undef main' >>bench.c
echo '#include "perf.h"' >>bench.c
for name in control enabled; do
flags=
if [ "$name" = control ];then flags=-DNO_TAPS;fi
"$CC" -std=gnu11 -Wall -Werror -Wno-unused-variable -Wno-unused-function -Wno-unused-const-variable -march=armv5te -marm -mfloat-abi=soft -static -O2 $flags bench.c -o "test-$name"
"$QEMU" -cpu arm926 "./test-$name" >"$name.csv"
done
