"""Construct an isolated ARM userspace test TU from the actual driver."""
from pathlib import Path
import sys
d=Path(sys.argv[1]).read_text()
def snippet(start,stop):
    i=d.index(start)
    return d[i:d.index(stop,i)]
parts=[snippet('struct t0_cause {','static inline struct t0_bank *t0_match'),
       snippet('/* Supplemental UP','static void t0_work('),
       snippet('static void t0_finish(', 'static int t0_set('),
       snippet('static int t0_set(','module_param_cb(t0_capture,')]
print('#include "shim.h"')
for p in parts:
    for l in p.splitlines():
        if not l.startswith('#include '):
            print(l)
print('#include "exercise.h"')
