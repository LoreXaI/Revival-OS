# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional regeneration from three pinned scripts and an existing closed archive."""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import runpy
from types import SimpleNamespace

PINS = ("971bb94d2d8b577cd67d16a646252ce52abe50e4247dc490bb283b299087bc15",
        "9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996",
        "8d8d622eb4817c6225cfb1554335d76804c3d0a7d3f78743ae3e9b45262309ed")
INDEX = "052a7808916ca45231df30f011e7c44b221f1e5c886aa005fcdc0a181764a6f9"
KEY = 'a' * 64


def pinned(path, digest):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError("input digest changed")
    return data


def reference(paths):
    base, guard, quiet = (pinned(p, sha) for p, sha in zip(paths, PINS, strict=True))
    g = runpy.run_path(str(paths[1]))
    q = runpy.run_path(str(paths[2]))
    fn, = (n for n in ast.parse(base).body if isinstance(n, ast.FunctionDef) and n.name == 'irq_guard')
    context = dict(key=KEY, vector=30, guard=SimpleNamespace(**g))
    exec(compile(ast.Module(body=[fn.body[1]], type_ignores=[]), 'fixture', 'exec'), context)
    body = (q['HEADER'] + context['cmd']).replace('/proc/$$/stat', 'proc/self/stat')
    body = body.replace('$$', '407').replace('/proc/', 'proc/')
    if '/proc/' in body:
        raise ValueError("fixture path")
    return body.encode('ascii'), g, q


def series(folder):
    files = json.loads(pinned(folder / 'manifest.json', INDEX))
    def read(key):
        return json.loads(pinned(folder / key, files[key]))
    result = read('result.json')
    if not result['postflight_verified'] or result['status'] != 'success':
        raise ValueError("unverified")
    key = 'quiet/irq-guard.json'
    rows = read(key)
    samples = []
    for i, row in enumerate(rows, 1):
        if row.get('failure') or row['sample'] != i:
            raise ValueError("incomplete")
        samples.append([row[k] - rows[0][k] for k in ('nas_uptime_cs', 'irq')] +
                       [row[k] for k in ('count', 'unhandled', 'last_unhandled_ms')])
    data = dict(schema='eth06-irq-fixture-v1', manifest_sha256=INDEX, input_sha256=files[key],
                fields=['relative_uptime_cs', 'relative_irq', 'count', 'unhandled', 'last_ms'],
                fit_allowed=False, timing_eligible=False, samples=samples)
    return (json.dumps(data, sort_keys=True, separators=(',', ':')) + '\n').encode()


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('scripts', type=Path, nargs=3)
    cli.add_argument('session', type=Path)
    cli.add_argument('output', type=Path)
    a = cli.parse_args()
    for name, payload in [('samples.json', series(a.session)),
                          ('reference.sh', reference(a.scripts)[0])]:
        with (a.output / name).open('xb') as f:
            f.write(payload)
