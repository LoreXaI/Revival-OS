"""Generate a lab-only custodian pinned to the exact ordinary and trial binaries."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import tempfile

BASE = 'bfbc1f3f0bfc10fc9ff207bb485934a61af4394a116b252335ed2ffcb13caebe'
HEALTH = 'bf751109fa786de2a3cd0d9a63ae887ef85ac87bc130437e458d03cdc8fc7a2e'
HERE = Path(__file__).resolve().parent


def digest(b):
    return sha256(b).hexdigest()


def build(cc, image, variant, dest):
    if digest(image.read_bytes()) != BASE:
        raise ValueError('p1')
    ref = sp.check_output(['debugfs', '-R', 'cat /usr/sbin/revival-storage-health-c', image],
                          stderr=sp.DEVNULL, timeout=10)
    trial = variant.read_bytes()
    if digest(ref) != HEALTH or not 4096 <= len(trial) <= 1024*1024:
        raise ValueError('binary')
    if trial[:7] != ref[:7] or trial[18:20] != b'\x28\x00':
        raise ValueError('ARM ELF required')
    dest.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory() as tmp:
        include = Path(tmp) / 'pins.h'
        with include.open('w') as f:
            for name, blob in [('ref',ref), ('trial',trial)]:
                f.write('static const unsigned char ' + name + '[] = {\n')
                for i in range(0, len(blob), 32):
                    f.write(','.join(map(str, blob[i:i+32])) + ',\n')
                f.write('};\n')
        sp.run([cc, '-static', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
                '-Wformat=2', '-fstack-protector-strong', '-s', '-I', tmp,
                HERE/'keeper.c', '-o', dest/'keeper'], check=True)
    (dest/'keeper').chmod(0o700)
    receipt = dict(p1=BASE, ref=HEALTH, trial=digest(trial),
                   keeper=digest((dest/'keeper').read_bytes()),
                   source=digest((HERE/'keeper.c').read_bytes()))
    (dest/'pins.json').write_text(json.dumps(receipt, sort_keys=True, indent=2)+'\n')
    print(json.dumps(receipt, sort_keys=True))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('cc')
    cli.add_argument('image', type=Path)
    cli.add_argument('variant', type=Path)
    cli.add_argument('dest', type=Path)
    build(**vars(cli.parse_args()))
