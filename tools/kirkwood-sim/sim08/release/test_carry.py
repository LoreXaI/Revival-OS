"""Exercise the same C function used by md_do_sync against an integer oracle."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from random import Random

from .carry import Carry
from .pacing import MASK

MAIN = """
#include <stdio.h>
#include <stdint.h>
typedef uint32_t u32;
#include "carry.h"
int main(void)
{
    struct md08_carry g = {0};
    u32 tick, limit, delta;
    while (scanf("%u%u%u",&tick,&limit,&delta)==3) {
        int delay=md08_update(&g,tick,limit,delta);
        printf("%d %u\\n",delay,g.whole*50+g.rem);
    }
    return 0;
}
"""


class CarryTests(unittest.TestCase):
    def test_exact_source(self):
        random = Random(801)
        model = Carry()
        tick = MASK - 2
        delay = 0
        expected = []
        records = []
        for i in range(50000):
            tick = (tick + random.choice([0, 1, 1, 2, 9, 10, 31, 32, 10000000])) & MASK
            rate = (
                32768
                if i < 100
                else random.choice(
                    [1000, 1000000, 8192, 33888, model.limit, model.limit]
                )
            )
            # A sequence of 1..128-sector operations crossing the MD checkpoint.
            delta = 0
            if not delay and i % 7:
                while delta < 256:
                    delta += random.randint(1, 128)
            records.append(f"{tick} {rate} {delta}")
            delay = model.step(tick, rate, delta)
            expected.append(f"{delay} {model.credit}")
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "trial"
            subprocess.run(
                [
                    "cc",
                    "-I",
                    str(Path(__file__).parent),
                    "-std=c11",
                    "-O2",
                    "-Wall",
                    "-Werror",
                    "-x",
                    "c",
                    "-",
                    "-o",
                    str(exe),
                ],
                input=MAIN,
                text=True,
                check=True,
            )
            out = subprocess.check_output(
                [exe],
                input="\n".join(records + ["0 999 0", "0 1000001 0", "0 1000 384"]),
                text=True,
            )
        self.assertEqual(out.splitlines()[:-3], expected)
        self.assertTrue(all(v.startswith("-1 ") for v in out.splitlines()[-3:]))
