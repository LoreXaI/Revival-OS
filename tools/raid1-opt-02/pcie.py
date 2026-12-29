#!/usr/bin/env python3
"""Decode a saved passive capture. No device I/O."""
import hashlib
import json
from pathlib import Path
import sys

PIN = '51878e7edc6473b7daaa224363cd831c54e736315702e8d4baebe6a0c6566fc7'


def decode(lines):
    ports = {}
    for address in ('0000:00:01.0', '0000:01:00.0'):
        def value(key):
            prefix = f'pcie {address} {key} '
            only, = [s.removeprefix(prefix) for s in lines if s.startswith(prefix)]
            return only
        fields = value('capability').split()
        raw = dict(item.split('=') for item in fields[1:])
        cap, ctl, link = (int(raw[key], 16) for key in ('devcap', 'devctl', 'lnksta'))
        codes = [cap & 7, (ctl >> 5) & 7, (ctl >> 12) & 7]
        if max(codes) > 5 or codes[0] < codes[1]:
            raise ValueError('reserved or inconsistent encoding')
        mpss, mps, mrrs = (128 << code for code in codes)
        if value('max_payload_supported_B') != (
                f'{mpss} max_payload_configured_B {mps} max_read_request_B {mrrs}'):
            raise ValueError('derived and reported fields differ')
        ports[address] = dict(vendor=value('vendor read'), device=value('device read'),
            revision=value('revision read'), capability=fields[0], **raw,
            MPSS_B=mpss, MPS_B=mps, MRRS_B=mrrs, speed_code=link & 15, lanes=(link >> 4) & 63)
    return ports


def project(data):
    sha = hashlib.sha256(data).hexdigest()
    d = json.loads(data)
    if sha != PIN or d['rc'] != 0:
        raise ValueError('source')
    rows = d['lines']
    lines = rows[16:17] + rows[19:47]
    return dict(raw_sha256=sha, query_sha256=d['query_sha256'], lines=lines,
                duration_ns=d['end_ns'] - d['begin_ns'], ports=decode(lines))


if __name__ == '__main__':
    data = Path(sys.argv[1]).read_bytes()
    if len(sys.argv) == 3 and sys.argv[2] == '--check':
        d = json.loads(data)
        if d['raw_sha256'] != PIN or d['ports'] != decode(d['lines']):
            raise ValueError('projection')
        print('OK')
    else:
        print(json.dumps(project(data), sort_keys=True, indent=2))
