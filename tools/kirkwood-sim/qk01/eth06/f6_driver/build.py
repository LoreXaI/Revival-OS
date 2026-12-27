"""Rebuild the original object before linking F6. Output must be private."""
from pathlib import Path
import runpy
import subprocess
import sys
import json
from derive import derive

helper = runpy.run_path(str(Path(__file__).resolve().parents[1]/'f25/build-v2/objects.py'))
driver = helper['DRIVER']
stock = '8670c371a44207b0de749b672e479e83f33a82c3c327aa6be5eba3eecc69af98'


def footprint(obj):
    def read(*cmd):
        return subprocess.check_output([*cmd, obj], text=True).splitlines()
    keep = ('txq_reclaim', 'rxq_refill', 't0_poll_body', 'mv643xx_eth_poll')
    symbols = {row[-1]: int(row[2]) for line in read('readelf', '-Ws')
               if (row := line.split()) and row[-1] in keep}
    frames = {row[0].split(':')[-1]: int(row[1]) for line in
              obj.with_suffix('.su').read_text().splitlines() if (row := line.split())}
    return dict(zip(('text_B', 'data_B', 'bss_B'), map(int, read('size')[-1].split()[:3])),
                max_frame_B=max(frames.values()), frames_B={k: frames[k] for k in keep},
                functions_B={k: symbols[k] for k in keep})


def build(source, tree, buildroot, out):
    src = derive(source.read_bytes())
    out.mkdir()
    with (out/'T0.c').open('x') as f:
        f.write(src)
    original = helper['compile_one'](out/'original', buildroot, tree, source, driver, True)
    if original['object_sha256'] != stock:
        raise ValueError('control object mismatch')
    obj = helper['compile_one'](out, buildroot, tree, out/'T0.c', driver, True)
    target = driver.with_suffix('.o')
    original.update(footprint(out/'original'/target))
    obj.update(footprint(out/target))
    return dict(control=original, experiment=obj)


if __name__ == '__main__':
    print(json.dumps(build(*(Path(p).resolve() for p in sys.argv[1:])), indent=2))
