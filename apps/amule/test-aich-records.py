#!/usr/bin/env python3
"""Independent eD2k/AICH oracle for synthetic fixtures and the daemon's persisted records."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

PART = 9728000
LEAF = 184320


def md4(data):
    return subprocess.check_output(['openssl', 'dgst', '-provider', 'legacy', '-md4', '-binary'], input=data)


def fixture(path):
    data = memoryview(path.read_bytes())
    leaves = []

    def node(start, end, is_left):
        size = end - start
        if size <= LEAF:
            value = hashlib.sha1(data[start:end]).digest()
            leaves.append(value)
            return value
        unit = PART if size > PART else LEAF
        blocks = (size + unit - 1) // unit
        split = start + (blocks + int(is_left)) // 2 * unit
        return hashlib.sha1(node(start, split, True) + node(split, end, False)).digest()

    if not data:
        raise ValueError(f'empty file is excluded from aMule sharing: {path}')
    root = node(0, len(data), True)
    parts = [md4(data[start:start + PART]) for start in range(0, len(data), PART)]
    if not len(data) % PART:
        parts.append(md4(b''))
    ed2k = md4(b''.join(parts)) if len(parts) > 1 else parts[0]
    return dict(name=path.name, bytes=len(data), aich=root.hex(), leaves=[x.hex() for x in leaves],
                ed2k=ed2k.hex(), parts=[x.hex() for x in parts] if len(parts) > 1 else [])


def check(fixtures, known2, known=None):
    observed = {}
    raw = known2.read_bytes()
    if raw[:1] != b'\x02':
        raise ValueError('bad known2_64.met header')
    pos = 1
    while pos < len(raw):
        root = raw[pos:pos + 20].hex()
        count = struct.unpack_from('<I', raw, pos + 20)[0]
        if root in observed or count < 1 or 24 + count * 20 > len(raw) - pos:
            raise ValueError('invalid, duplicated or incomplete root record')
        start = pos + 24
        observed[root] = [raw[i:i+20].hex() for i in range(start, start + count*20, 20)]
        pos = start + count*20
    expected = {f['aich']: f['leaves'] for f in fixtures}
    if expected != observed:
        raise ValueError('AICH root set or ordered leaf data differ')
    if known:
        raw = known.read_bytes()
        if struct.unpack_from('<I', raw, 1)[0] != len(fixtures):
            raise ValueError('known.met file count')
        for f in fixtures:
            # Consecutive native eD2k record fields following the variable file timestamp.
            marker = (bytes.fromhex(f['ed2k']) + struct.pack('<H', len(f['parts'])) +
                      b''.join(bytes.fromhex(h) for h in f['parts']))
            if raw.count(marker) != 1:
                raise ValueError(f"eD2k root or part digests differ: {f['name']}")
    return len(fixtures), sum(len(f['leaves']) for f in fixtures)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files', nargs='+', type=Path)
    parser.add_argument('--known2', type=Path)
    parser.add_argument('--known', type=Path)
    parser.add_argument('--manifest', type=Path)
    args = parser.parse_args()
    fixtures = [fixture(p) for p in args.files]
    if args.manifest:
        args.manifest.write_text(json.dumps(fixtures, indent=2) + '\n')
    if args.known2:
        print('PASS %d roots, %d ordered AICH leaves' % check(fixtures, args.known2, args.known))
    else:
        for f in fixtures:
            print(f"{f['name']} {f['bytes']} {f['ed2k']} {f['aich']} {len(f['leaves'])}")
