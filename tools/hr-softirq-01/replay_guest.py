#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""Replay five private-network ARM926 ABI-2 captures archived as base64."""
from base64 import b64decode
import json
from pathlib import Path
import sys
import zlib

from trace import report, require

EXPECTED = {'ref': (192, 0), 'obs': (963, 1), 'hrlog': (963, 2),
            'hr': (0, 2), 'ref2': (192, 0)}


def summarize(data):
    require(set(data) == set(EXPECTED), 'profiles')
    result = {}
    generation = 0
    for name, profile in EXPECTED.items():
        decoder = zlib.decompressobj()
        blob = decoder.decompress(b64decode(data[name], validate=True), 4194305)
        require(decoder.eof and not decoder.unused_data, 'invalid archive')
        info = report(blob)
        h = info['header']
        require((h['mask'], h['mode']) == profile and h['generation'] > generation,
                'profile or generation')
        generation = h['generation']
        d = info['observed']
        result[name] = dict(sha256=info['sha256'], events=h['count'],
                            ticks=d['tick_update_ns']['n'], net_rx=d['net_rx']['duration_ns']['n'],
                            decisions=info.get('checkpoints'))
        require(not d['observed_s9'], 'unexpected H3')
    return result


if __name__ == '__main__':
    source = json.loads(Path(sys.argv[1]).read_text())
    actual = summarize(source['capture_zlib_b64'])
    require(json.loads(json.dumps(actual)) == source['expected'], 'guest summary mismatch')
    for key, row in actual.items():
        print(key, row['events'], row['ticks'], row['net_rx'])
