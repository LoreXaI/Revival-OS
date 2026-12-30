"""Measure public assets of the package against the untouched BBL-01 baseline."""
from pathlib import Path
import gzip
import json
import runpy
import subprocess
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
BASE = '2c7ac27104ec13dcdff196102cd52e9c16ebeee6'
FILES = ('index.html', 'view-storage-recovery.js', 'storage.css', 'view-layout.js')


def sizes(src, dst):
    build = runpy.run_path(str(src/'ui/phase4/dashboard_assets.py'))['build_public']
    build(dst, packages=True, media=True)
    return {f: (dst/f).read_bytes() for f in FILES}


with TemporaryDirectory() as work:
    private = Path(work)
    plain = private/'src'
    for name in ('ui/phase4', 'ui/static/style.css'):
        files = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', BASE, '--', name],
                                        cwd=ROOT, text=True).splitlines()
        for f in files:
            if not f.endswith(('.html', '.css', '.js', 'dashboard_assets.py')):
                continue
            path = plain/f
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(subprocess.check_output(['git', 'show', BASE+':'+f], cwd=ROOT))
    before = sizes(plain, private/'before')
    after = sizes(ROOT, private/'after')
    result = {}
    for f in FILES:
        left, right = before[f], after[f]
        result[f] = dict(before=len(left), after=len(right), delta=len(right)-len(left),
                         gzip_delta=len(gzip.compress(right, mtime=0))-len(gzip.compress(left, mtime=0)))
    print(json.dumps(result, indent=2))
