"""Compare scheduler options on the exact ARM smartctl with synthetic replies."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

from check import IMAGE, SMART, check, digest, prepare
from parity import query, here

def decode(output):
    awk = here.parents[2]/'buildroot/full-system/storage-policy/storage-smart-decode.awk'
    return sp.check_output(['busybox','awk','-v','failed=0','-f',awk], text=True, input=output)


def compare(root, case, opts, extra):
    traces = {}
    for mode, rc in ((255, 0), (0, 90), (1, 90), (2, 91)):
        for temp in (29, 33, 40):
            a = query(root, mode, opts, temp)
            b = query(root, mode, opts+[extra], temp)
            check(a.returncode == b.returncode == rc and a.stderr == b.stderr, 'path changed')
            calls = [r for r in a.stderr.splitlines() if not r.startswith('SAT16 ')]
            expected = 5 if case == 'scheduler' else 7
            check(len(calls) == (1 if rc else expected), 'CDB count')
            check(calls == traces.setdefault(mode, calls), 'temperature changed requests')
            if rc:
                check(a.stdout == b.stdout and 'Temperature_Celsius' not in b.stdout, 'veto')
                continue
            status = 'Self-test execution status:      ( 247)'
            check(status in b.stdout, 'self-test status')
            if case == 'scheduler':
                check(b.stdout.startswith(a.stdout.rstrip()) and status in a.stdout, 'status changed')
            else:
                check(status not in a.stdout and decode(a.stdout) == decode(b.stdout), 'Health changed')
            rows = [r.split() for r in b.stdout.splitlines() if r.strip().startswith('194 ')]
            check(len(rows) == 1 and rows[0][9] == str(temp), 'attribute')
    return traces


def main(cc, img, qemu):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        prepare(root, Path(img), Path(qemu))
        sp.run([cc, '-Wall', '-Werror', '-shared', '-fPIC', '-DSMART_DATA',
                here/'reply.c', '-o', root/'reply.so'], check=True)
        traces = {}
        for case, opts, extra in (('scheduler', ['-H', '-c'], '-A'),
                                  ('health', ['-H', '-A', '-l', 'error', '-l', 'selftest'], '-c')):
            traces[case] = compare(root, case, opts, extra)
        print(json.dumps(dict(p1=IMAGE, smartctl=digest(root/SMART[1:]), sat16_equal_pairs=24,
                              scope='synthetic regular file, CDB hex / bytes / timeout ms',
                              traces=traces), indent=2))

if __name__ == '__main__':
    main(*sys.argv[1:])
