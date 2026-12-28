"""Validate RAM source witnesses in addition to the B03 SMB and RAID contract."""
import argparse
import json
from pathlib import Path
import runpy

base = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'b03' / 'reduce.py'))
require = base['require']
sha = base['sha']
PROBE = '/srv/revival/data/probe'
MD = '/srv/revival/data'


def collect(folder):
    source = base['collect'](folder)
    ram = folder / 'ram.jsonl'
    source['ram'] = [json.loads(x) for x in ram.read_text().splitlines()]
    source['ram_sha256'] = sha(ram)
    return source


def calculate(source):
    ram = source['ram']
    stages = ['initial', 'mounted']
    for i in range(5):
        stages += [f'pre-{i}', f'post-{i}']
    stages.append('released')
    require([r['stage'] for r in ram] == stages)
    for r in ram:
        require(r['rights'] == ram[0]['rights'] and r['rights'][2] == 700)
        require(r['parent'] == ram[0]['parent'])
        memory = r['memory_KiB']
        require(memory['SwapTotal'] == memory['SwapFree'] == 0 and memory['MemAvailable'] > 0)
        require([m[:2] for m in r['mounts'] if m[0] == MD] == [[MD, 'ext4']])
        if r['stage'] in ('initial', 'released'):
            require(r['device'] == r['parent'] and len(r['mounts']) == 1 and not r['files'])
        else:
            require(r['device'] == ram[1]['device'] != r['parent'] and len(r['mounts']) == 2)
            require(any(m[:2] == [PROBE, 'tmpfs'] and 'noswap' in m[2].split(',')
                        for m in r['mounts']))
            payload = [] if r['stage'] == 'mounted' else [[r['device'], 49*1048576, 644]]
            require(r['files'] == payload)
    return base['calculate'](source)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    path = parser.parse_args().source
    if path.is_dir():
        source = collect(path)
        doc = dict(schema='sim07-arm926-smb-ram-v1', fit=False, source=source,
                   clock='PC CLOCK_MONOTONIC ns relative to GET begin per window',
                   times=['submit_end_ns','recv_end_ns','sink_end_ns'],
                   md='512-byte sector delta between surrounding samples, includes edges',
                   ram='guest tmpfs,noswap; rights=[uid,gid,mode]; files=[device,bytes,mode]',
                   windows=calculate(source))
        print(json.dumps(doc, sort_keys=True, separators=(',', ':')))
    else:
        doc = json.loads(path.read_text())
        require(doc['schema'] == 'sim07-arm926-smb-ram-v1' and doc['fit'] is False
                and doc['windows'] == calculate(doc['source']))
        print(json.dumps(doc['windows'], sort_keys=True, indent=2))
