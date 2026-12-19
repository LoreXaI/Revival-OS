"""Run the five profiles and 32-bit conversion boundaries with real driver functions."""
import argparse
from pathlib import Path
from study import PROFILES
import test_thresholds as harness

# Independent expected register values, including pathological inputs. No hardware.
EXPECTED = [(0, 0), (2, 7500), (2, 15000), (4, 15000), (4, 37500)]
CASES = [(count, usecs, c, t) for (count, usecs), (c, t)
         in zip(PROFILES.values(), EXPECTED, strict=True)] + [
    (0, 250, 0, 0), (255, 0, 0, 0), (1, 1, 1, 150),
    (255, 111848, 255, 16777200), (256, 111849, 255, 16777215),
    (1, 28633115, 1, 16777215), (1, 28633116, 1, 104),
    (-1, 50, 255, 7500), (1, -1, 1, 16777215),
    (2147483647, 2147483647, 255, 16777215), (-2147483648, -2147483648, 255, 0),
    (0, 0, 0, 0)
]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('sources', type=Path, nargs='+')
    # Preserve the original C assertions on the programmed registers and masks.
    setup, cases = harness.CHECKS.split('} cases[] = {')
    tail = cases.split('};', 1)[1]
    code = setup + '} cases[] = {\n' + ''.join('    {%d, %d, %d, %d},\n' % row
                                                for row in CASES) + '};' + tail
    for filename in parser.parse_args().sources:
        harness.check(filename, code)
