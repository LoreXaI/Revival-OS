"""Reproduce the exact public evidence from the reviewed integration snapshot."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = 'a6937950e0dbd5725e508827a3f38e0b5bc1a4c1'
FILES = {
    'kernel.json': 'kernel/result.json',
    'arm926.json': 'qualification/report.json',
    'ethernet.json': 'ethernet/evidence/summary.json',
    'method.json': 'ethernet/evidence/bench-review.json',
    'xor.json': 'xor/evidence/summary.json',
    'qk-attempts.json': 'root/qk-attempts.json',
    'qk-results.json': 'root/qk-results.json',
    'qk-control.json': 'root/qk-control.json',
}


def main():
    directory = ROOT/'wiki/docs/testing/evidence/rc-int-01/rev2'
    data, sources = {}, {}
    for name, suffix in FILES.items():
        path = 'tools/rc-int-01/' + suffix
        sources[name] = SNAPSHOT + ':' + path
        content = subprocess.check_output(['git', 'show', sources[name]], cwd=ROOT)
        json.loads(content)
        data[name] = content
    manifest = dict(topic='rc-int-01', version='rev2', sources=sources,
                    environment='TS-419P+ static build checks, host fixtures, ARM926 guests and synthetic replay',
                    physical=False, fit_allowed=False,
                    limits='No physical timings, Marvell provider attribution or NOR qualification',
                    reproduce='python3 -B tools/rc-int-01/wiki.py from this Git history. '
                              'Original logs and target images remain private. See tools/rc-int-01/README.md.',
                    attachments={k:sha256(v).hexdigest() for k,v in data.items()})
    data['manifest.json'] = (json.dumps(manifest, indent=2, sort_keys=True)+'\n').encode()
    data['SHA256SUMS.txt'] = ''.join(f'{sha256(data[k]).hexdigest()}  {k}\n' for k in sorted(data)).encode()
    directory.mkdir(parents=True, exist_ok=True)
    for name, content in data.items():
        target = directory / name
        if target.exists():
            if target.read_bytes() != content:
                raise ValueError(f'changed evidence, use a new version: {name}')
        else:
            target.write_bytes(content)


if __name__ == '__main__':
    main()
