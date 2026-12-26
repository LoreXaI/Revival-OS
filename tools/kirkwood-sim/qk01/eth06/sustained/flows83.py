# SPDX-License-Identifier: GPL-3.0-or-later
"""One line per physical TCP flow. This is a projection of turn83-v1, not a new lot."""
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

from . import MIB, require
from .review83 import flow, review

MANIFEST = 'b21935fa3242e9f846c2a70d041d60b5120bd1666e60dbb1a33176df2b225948'
SOURCES = ('pilot', 'dual-h3', 'matrix-83i', 'matrix-83j', 'singles')


def rows(root):
    require(sha256((root / 'manifest.json').read_bytes()).hexdigest() == MANIFEST, 'lot')
    review(root)
    for name in SOURCES:
        record = json.loads((root / f'{name}.json').read_bytes())
        require(record['md_no_io'] and record['returned']['status'] == 'pass', 'postflight')
        for pair in record.get('groups', [record]):
            for item in pair['series']:
                role = 'tx' if item['sender'] in ('ge0', 'ge1') else 'rx'
                port = item['sender' if role == 'tx' else 'receiver']
                endpoint = item[role]
                sender = item['tx']['tcp']
                require(port in ('ge0', 'ge1') and item['tx']['mss'] == [1448, 1448], 'path')
                yield dict(execution=record.get('execution', '83e'), source=name+'.json',
                           flow_id=item['id'], nas_port=port, nas_direction=role,
                           pair_ge0_ge1=pair.get('direction', 'tx-tx' if name == 'dual-h3' else ''),
                           overlap_ns=pair.get('overlap_ns'), size_B=item['size_B'],
                           offer_MiB_s=item['offer_MiB_s'], nas_body_MiB_s=endpoint['body_MiB_s'],
                           nas_max_block_gap_ns=endpoint['max_gap_ns'],
                           nas_process_cpu_ns=endpoint['cpu_ns'],
                           nas_process_ms_per_MiB=endpoint['cpu_ns']*MIB/item['size_B']/1e6,
                           original_data_segments=flow(item), retrans=sender['total_retrans'],
                           retrans_B=sender['bytes_retrans'], dsack=sender['dsack_dups'],
                           rto=sender['total_rto'])


def export(root, stream):
    records = list(rows(root))
    writer = csv.DictWriter(stream, fieldnames=list(records[0]), lineterminator='\n')
    writer.writeheader()
    writer.writerows(records)


if __name__ == '__main__':
    export(Path(sys.argv[1]), sys.stdout)
