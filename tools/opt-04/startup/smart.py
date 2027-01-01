"""Compare scheduler options on the exact ARM smartctl with synthetic replies."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from check import IMAGE, SMART, check, digest, prepare
from parity import query, here

def main(cc, img, qemu):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        prepare(root, Path(img), Path(qemu))
        sp.run([cc, '-Wall', '-Werror', '-shared', '-fPIC', '-DSMART_DATA',
                here/'reply.c', '-o', root/'reply.so'], check=True)
        traces = {}
        for mode, rc in ((255, 0), (0, 90), (1, 90), (2, 91)):
            for temp in (29, 33, 40):
                a, b = [query(root, mode, opts, temp)
                        for opts in (['-H', '-c'], ['-H', '-c', '-A'])]
                check(a.returncode == b.returncode == rc and a.stderr == b.stderr, 'path changed')
                calls = [r for r in a.stderr.splitlines() if not r.startswith('SAT16 ')]
                check(len(calls) == (1 if rc else 5), 'CDB count')
                check(calls == traces.setdefault(mode, calls), 'temperature changed requests')
                if rc:
                    check(a.stdout == b.stdout and 'Temperature_Celsius' not in b.stdout, 'veto')
                    continue
                check(b.stdout.startswith(a.stdout.rstrip()) and
                      'Self-test execution status:      ( 247)' in a.stdout, 'self-test status')
                rows = [r.split() for r in b.stdout.splitlines() if r.strip().startswith('194 ')]
                check(len(rows) == 1 and rows[0][9] == str(temp), 'attribute')
        print(json.dumps(dict(p1=IMAGE, smartctl=digest(root/SMART[1:]), sat16_equal_pairs=12,
                              scope='synthetic regular file, CDB hex / bytes / timeout ms',
                              traces=traces), indent=2))

if __name__ == '__main__':
    main(*sys.argv[1:])
