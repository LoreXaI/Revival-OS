# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional local cross-check against the unmodified simulator and A's reductions."""
from pathlib import Path
import math
import sys
import json

if __package__:
    from . import opt02, extract
else:
    import opt02
    import extract


def verify(raw, old):
    data = extract.extract(raw, old/'wiki/docs/testing/evidence')
    opt02.require(data == opt02.load(), 'source drift')
    sys.path.insert(0, str(old/'tools/kirkwood-sim'))
    from mem04c import pcie
    link = pcie.profile96()
    result = opt02.report(data)
    for row in result['ceilings']:
        opt02.require(link.ceiling(row['payload_B'], row['overhead_B']) ==
                      row['logical_MiB_s'], 'PCIe mismatch')
    for variant, profile in result['physical'].items():
        source = data['windows'][variant]['source']
        previous = json.loads((raw/source).read_bytes())
        for new, old_row in zip([profile['total'], *profile['intervals']],
                                [previous['total'], *previous['intervals']], strict=True):
            for key in ('cpu_ms_MiB', 'rate_MiB_s', 'reads_MiB', 'storage_irq_MiB'):
                opt02.require(math.isclose(new[key], old_row[key], rel_tol=1e-10), key)
    print('PASS 6 PCIe ceilings, 5 totals + 40 intervals, 4 metrics each')


if __name__ == '__main__':
    verify(*map(Path, sys.argv[1:]))
