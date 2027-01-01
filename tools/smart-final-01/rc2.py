"""Reproduce the unsigned RC2 from the qualified combined-8 regular file."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

from layer import attributes, debug, require, sha, verify_tree

ROOT = Path(__file__).resolve().parents[2]
BASE = '464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a'
LABEL = '/etc/revival/release'


def compose(source, output):
    require(source.is_file() and source.stat().st_size == 128 << 20, 'regular p1 image')
    data = source.read_bytes()
    require(hashlib.sha256(data).hexdigest() == BASE, 'combined-8')
    version = (ROOT / 'VERSION').read_bytes()
    require(version == b'1.91-rc2\n', 'RC2 only')
    output.mkdir(mode=0o700)
    image = output / 'candidate.ext4'
    # The pinned ext4 file has a single plain extent. Only edit the new copy.
    with image.open('xb') as f:
        f.write(data)
    old = debug(image, 'cat ' + LABEL)
    require(old == b'1.91-rc1\n' and attributes(image, LABEL) == '0644', 'old release')
    block = int(debug(image, 'bmap ' + LABEL + ' 0'))
    offset = block * 4096
    require(block > 0 and data[offset:offset+len(old)] == old, 'label extent')
    expected = data[:offset] + version + data[offset+len(old):]
    with image.open('r+b') as f:
        f.seek(offset)
        f.write(version)
    require(image.read_bytes() == expected and debug(image, 'cat ' + LABEL) == version, 'readback')
    subprocess.run(['e2fsck', '-fn', image], check=True, stdout=subprocess.DEVNULL)
    before, after = verify_tree(source), verify_tree(image)
    require(sha(source) == BASE and before.keys() == after.keys(), 'source and paths')
    delta = {k: [before[k], after[k]] for k in before if before[k] != after[k]}
    require(list(delta) == [LABEL], 'unexpected package change')
    result = dict(source=BASE, rollback=BASE, p1=sha(image), delta=delta,
                  version=version.decode().strip(), return_version=old.decode().strip(),
                  signed_for_device=False)
    (output / 'p1.json').write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
    print(result['p1'])


if __name__ == '__main__':
    os.umask(0o077)
    compose(Path(sys.argv[1]), Path(sys.argv[2]))
