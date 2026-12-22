# SPDX-License-Identifier: GPL-3.0-or-later
"""Local paired cost sanity check including process startup. No H3 estimate."""
from pathlib import Path
import json
import resource
import subprocess
import sys
import tempfile
import time

if not __debug__ or len(sys.argv) < 4:
    raise SystemExit('usage: check_cost.py TREE ORIGINAL SD1 [EMU OPTIONS]')
tree = Path(sys.argv[1]).resolve()
sys.path[:0] = [str(tree/'health'), str(tree/'listener')]
from fixture import args, create_health, locked
from listener_fixture import create_listener

count = 128
requests = b''.join(f'{i}\n'.encode() for i in range(1, count+1))


def cpu():
    usage = resource.getrusage(resource.RUSAGE_CHILDREN)
    return round(1e6 * (usage.ru_utime + usage.ru_stime))


def sample(variant):
    argv = sys.argv[4:] + [sys.argv[2+variant]] + args(root)
    c, t = cpu(), time.monotonic_ns()
    run = subprocess.run(argv, input=requests, capture_output=True, check=True, timeout=20)
    wall_ns, cpu_us = time.monotonic_ns() - t, cpu() - c
    assert not run.stderr and run.stdout.count(b' standby=') == count
    return dict(cpu_us=cpu_us, wall_ns=wall_ns), run.stdout


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    create_listener(root)
    create_health(root)
    store = root/'run/revival-storage-health'
    (store/'protection-input').write_bytes(
        b'3205\n81 x standby - - passed good x x\n82 x standby - - passed good x x\n')
    (store/'diagnostic-0').write_bytes(b'81 passed good 3200 yes\n{}\n')
    (store/'diagnostic-1').write_bytes(b'82 passed good 1410 yes\n{}\n')
    (root/'run/revival-storage-protection/status.json').write_bytes(
        b'{"schema":1,"mode":"normal","evaluated_generation":1001}')
    pairs = []
    with locked(root):
        for i in range(8):
            row = {}
            for variant in (i % 2, 1 - i % 2):
                row[variant] = sample(variant)
            assert row[0][1] == row[1][1]
            pairs.append(dict(first=('original','sd1')[i % 2],
                              original=row[0][0], sd1=row[1][0]))
print(json.dumps(dict(samples_per_process=count, pairs=pairs), indent=2))
