# SPDX-License-Identifier: GPL-3.0-or-later
"""Read only the five admitted totals and their intervals, plus RAM1 and PCIe."""
from pathlib import Path
import hashlib
import json
import sys
from statistics import median

SOURCES = {
    'REF': ('ref-solo-01.json', 'b28058bb8c7674e9f5d09926d101e22d121649e52ce29b2a56dd060be7f44989'),
    'LDMIA': ('ldmia-solo-01.json', '8155c7a7ae388546b82b0919337eea37b917cc7b9140306875a0efada39d7a4c'),
    'LDMIA-U': ('u-solo-02.json', 'ad993117875a2736914767679cf3395fbe2b2767af2f4441cd1555e8df542689'),
    'LDMIA-R': ('r-solo-02.json', 'bc4d7675e6e243c52c8d096ca7149235383a9591c778e2b54b239df0fc54ad6c'),
    'LDMIA-R-U': ('ru-solo-03.json', 'a6603b08e4f08f02452157623f3e2f0b81d7fd6aaf478e09fceb3d6939289d1b'),
}
RAM = '85f7c8090caca646fe702b6f9477c1a164c08f5ebb0d0434cf16c513af3770cd'
PCI = '3e629859718d6aeaa7eefd52ff5cd6f880af4fd2a222afbcdc088179ab2a2d26'
METHODS = ('REF', 'C1', 'C4', 'BITMAP', 'LDMIA')


def read(path, pin):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != pin:
        raise ValueError(path.name)
    return data


def sample(t):
    return dict(span_ms=round(1000*t['span_s']), progress_KiB=t['progress_KiB'],
                ticks=t['ticks'], storage_irq=t['irq']['storage'],
                members=[{k: m[k] for k in ('read_ops', 'merged', 'read_sectors', 'weighted_ms')}
                         for m in t['members']])


def extract(raw, evidence):
    platform = json.loads(read(evidence/'mem04c-pcie/v1/pcie.json', PCI))
    ram = read(evidence/'mem04c/ram1/ram.txt', RAM).decode().splitlines()
    rows = [list(map(int, row.split())) for row in ram[1:-1]]
    if len(rows) != 160 or ram[-1] != 'RAM1 DONE':
        raise ValueError('RAM1 coverage')
    costs = {str(p*8): {name: median(r[6] for r in rows if r[2] == p and r[4] == i)/4e6
                        for i, name in enumerate(METHODS)} for p in (1, 16, 256)}
    data = dict(schema='opt02-2', ram1_process_ms_MiB_by_pair_KiB=costs,
                ports=platform['ports'], windows={}, ram_sha256=RAM, pcie_sha256=PCI)
    for variant, (name, pin) in SOURCES.items():
        doc = json.loads(read(raw/name, pin))
        if (doc['variant'] != variant or doc['cap_KiB_s'] is not None or doc['historical']
                or len(doc['intervals']) != 8):
            raise ValueError(variant)
        data['windows'][variant] = dict(source=name, sha256=pin, parent_sha256=doc['parent_sha256'],
                                        total=sample(doc['total']),
                                        series=[sample(t) for t in doc['intervals']])
    return data


if __name__ == '__main__':
    print(json.dumps(extract(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, sort_keys=True))
