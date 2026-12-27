# SPDX-License-Identifier: GPL-3.0-or-later
"""Join F1 member files to a common guard delta. Never assign a validation split."""
from hashlib import sha256
import json
from pathlib import Path
import re

from .. import repeats
from ..f25.clock.decode import require
from .controls import metrics


def read(path, pin):
    require(path.is_file() and not path.is_symlink(), 'regular evidence')
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == pin, 'evidence digest')
    return raw


def banks(folder, pin, mode):
    """The custodian must independently authenticate the manifest and release."""
    folder = Path(folder)
    meta = json.loads(read(folder/'capture.json', pin))
    require(meta['schema'] == 'f5-frozen-banks-v1' and meta['mode'] == mode, 'bank manifest')
    require(mode in ('off','t0','mixed'), 'instrument state')
    specs = {}
    if mode != 'off':
        specs['poll'] = ('t0.txt','poll.bin')
    if mode == 'mixed':
        specs['events'] = ('events.txt','bank2.bin')
    names = {name for item in specs.values() for name in item}
    require(set(meta['files']) == names and {p.name for p in folder.iterdir()} ==
            names | {'capture.json'}, 'bank set')

    def content(name):
        item = meta['files'][name]
        blob = read(folder/name, item['sha256'])
        require(len(blob) == item['bytes'], 'bank length')
        return blob
    return {k:tuple(content(n) for n in files) for k,files in specs.items()}


def endpoint(folder, pin, group_id, case, delta):
    """No clock conversion between the H3 body and the PC guard interval."""
    folder = Path(folder)
    g = json.loads(read(folder/'group.json', pin))
    direction, layout = case.split('-')
    n = 2 if layout == 'pair' else 1
    require(direction in ('rx','tx') and layout in ('pair','single') and
            re.fullmatch('[a-z0-9-]+', group_id) and g['id'] == group_id, 'group identity')
    require(all(g[k] is True for k in ('eligible','matched','integrity'))
            and g['fit_allowed'] is False and g['aggregate_B'] == 32 << 20 and
            len(g['flows']) == len(set(g['pair_sha256'])) == len(g['pair_sha256']) == n
            and (n == 1 or g['overlap_verified'] is True), 'GE0 group')
    flows, proxy = [], []
    for i, (f, digest) in enumerate(zip(g['flows'], g['pair_sha256'], strict=True), 1):
        name = f'{group_id}-{i:02}'
        require(f['id'] == name and f['direction'] == direction.upper() and
                f['MiB'] == 32//n and f['rate_MiB_s'] == 4//n and
                (f['source'], f['target']) == (('ge0','ryzen') if direction == 'tx'
                                              else ('ryzen','ge0')), 'flow profile')
        member = folder/name
        require(not member.is_symlink(), 'pair alias')
        p = json.loads(read(member/'pair.json', digest))
        require(p['status'] == 'complete' and p['unconfirmed'] == [] and p['result'] == f
                and all(f[k] == v for k,v in p['spec'].items()), 'pair identity or verdict')
        for role in ('tx','rx'):
            for edge in ('before','after'):
                require(p['details'][role][edge]['tcp']['snd_mss'] == 1448, 'MSS')
        require(f['tx' if direction == 'tx' else 'rx']['hz'] == 100 and
                f['rx']['tcp']['bytes_received'] == (32 << 20)//n, 'clock or dose')
        flow = {k:f['tx']['tcp'][k] for k in repeats.COUNTERS if k != 'peer_ooo'}
        flow['peer_ooo'] = f['rx']['tcp']['rcv_ooopack']
        flows.append(flow)
        if direction == 'rx':
            rx = p['details']['rx']
            proxy.append(dict(pair_sha256=digest, port='ge0',
                              begin=rx['before']['global']['processed'],
                              end=rx['after']['global']['processed'],
                              data_segs_in=f['rx']['tcp']['data_segs_in']))
    cpu = [repeats.count(v) for v in delta['cpu_ticks']]
    require(len(cpu) == 10, 'CPU fields')
    row = dict(direction=g['direction'], arm=g['arm'], slot=g['slot'], flows=flows,
               all_ticks=sum(cpu[:8]), busy_ticks=sum(cpu[k] for k in (0,1,2,5,6)),
               ge0_irq=delta['irq'], h3_ns=g['hosts']['ge0']['body_intervals_ns'])
    metrics(row, case)
    return row, proxy or None


def replay(root):
    """Reuse the archived F1 groups only for testing the reader, without scoring."""
    from .. import gro
    out = []
    for b in range(1,5):
        base = Path(root)/f'eth06-f1-repeats-b{b:02}'
        for direction in ('tx','rx'):
            for arm, shape in (('b','pair'),('c','single')):
                name = f'eth06-f1-r{b}-{direction}-{arm}'
                path = base/name
                pin = sha256((path/'group.json').read_bytes()).hexdigest()
                delta = json.loads((path/'guardian/review.json').read_bytes())['delta']
                ref = json.loads((path/'result.json').read_bytes())['result']
                row, rx = endpoint(path, pin, name, direction+'-'+shape, delta)
                require(row['busy_ticks'] == ref['ge0_system_cpu']['busy_ticks']
                        and row['all_ticks'] == ref['ge0_system_cpu']['all_ticks']
                        and row['ge0_irq'] == ref['ge0_delta']['irq'], 'historical CPU/IRQ')
                if rx:
                    gro.proxy(rx)
                out.append(dict(id=name, group_sha256=pin, flows=len(row['flows']),
                                cpu_irq_equal=True, proxy_checked=bool(rx)))
    return dict(schema='eth06-replay-85-v1', historical=True, validation=False, groups=out)


if __name__ == '__main__':
    import sys
    print(json.dumps(replay(sys.argv[1]), sort_keys=True, indent=2))
