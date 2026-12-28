"""Reconstruct B05 from the pinned B03/B04 contracts plus the new edge data."""
import argparse
import hashlib
import json
from pathlib import Path
import runpy

ROOT = Path(__file__).resolve().parents[2] / 'sim07/guest'
ORDER = [(1, 'idle'), (1, 'check'), (1, 'check'), (1, 'check'), (1, 'idle')]
LIMITS = [None, 8192, 32768, 16384, None]
SCHEMA = 'sim07b-arm926-smb-ram-v1'
PINS = {
    'b03/reduce.py': 'ef2738d2d241ca4a63b90468b693eb77483a1f31f2955574f6fcb1c4b654b2a1',
    'b04/reduce.py': 'f52f01e04206752d242419dae0cb391f4e04d34003211a867d60741a17fb3392',
}


def require(ok):
    if not ok:
        raise ValueError('incomplete or inconsistent B05 evidence')


def contract():
    for name, pin in PINS.items():
        require(hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == pin)
    b04 = runpy.run_path(str(ROOT / 'b04/reduce.py'))
    b03 = b04['base']
    # Preserve B03 trace, QD, tree, digest, completion and B04 tmpfs checks.
    # B05's lower cap can advance both members without a sync_completed update.
    src = (ROOT / 'b03/reduce.py').read_text()
    for old, new in [
        ("plan['md_cap_KiB_s'] == 32768", "plan['md_cap_KiB_s'] == LIMITS"),
        ('0 <= a < b < total', '0 <= a <= b < total'),
    ]:
        require(src.count(old) == 1)
        src = src.replace(old, new)
    exec(compile(src, 'B05-md-contract', 'exec'), b03)
    b03.update(ORDER=ORDER, LIMITS=LIMITS)
    return b04


BASE = contract()


def collect(folder):
    source = BASE['collect'](folder)
    for i, item in enumerate(source['runs']):
        before = item['before']
        pre = before.pop('pre')
        with (folder / f'b03-{i}' / 'trace.csv').open() as f:
            import csv
            origin = int(next(csv.DictReader(f))['start_ns'])
        for k in ('start_ns', 'end_ns'):
            pre[k] -= origin
        item['pre'] = {'md': pre, 'idx': i}
    return source


def interval(first, last):
    require(first['end_ns'] < last['start_ns'])
    ticks = [y-x for x, y in zip(first['cpu_ticks'], last['cpu_ticks'])]
    sectors = [last[k][2] - first[k][2] for k in ('sdb_stat', 'sdc_stat')]
    require(min(ticks) >= 0 and min(sectors) >= 0 and sum(ticks) > 0)
    duration = round(last['uptime_s'] - first['uptime_s'], 2)
    require(duration > 0)
    return dict(cpu_ticks=ticks, busy_ticks=sum(ticks)-ticks[3]-ticks[4],
                elapsed_guest_s=duration, member_sectors=sectors)


def calculate(source):
    plan = source['plan']
    require(plan['lead_s'] == 5 and plan['md_cap_KiB_s'] == LIMITS)
    blob = json.dumps(plan, sort_keys=True, indent=2) + '\n'
    require(hashlib.sha256(blob.encode()).hexdigest() == source['plan_sha256'])
    windows = BASE['calculate'](source)
    orig = source['runs'][0]['pre']['md']['speed_max']
    require(orig.endswith(' (system)'))
    for i, (window, item, cap) in enumerate(zip(windows, source['runs'], LIMITS)):
        keys = ['pre', 'before', 'after'] + (['restore'] if cap else [])
        for key in keys:
            md = item[key]['md']
            target = f'{cap} (local)' if cap and key in ('before', 'after') else orig
            require(item[key]['idx'] == i and md['speed_max'] == target)
            require(len(md['sdb_stat']) == len(md['sdc_stat']) == 17 and
                    len(md['cpu_ticks']) == 8 and md['start_ns'] <= md['end_ns'])
        pre, before, after = [item[k]['md'] for k in keys[:3]]
        require(pre['status'] == ['idle', 'none', '0', '0'])
        lead = interval(pre, before)
        body = interval(before, after)
        require(lead['elapsed_guest_s'] >= 5)
        if cap:
            require(item['restore']['md']['start_ns'] > after['end_ns'])
            require(min(body['member_sectors']) > 0)
        window.update(md_cap_KiB_s=cap, lead=lead, surrounding_get=body,
                      sync_progress=('sync_completed' if window['md_sector_delta']
                                     else 'member_only' if cap else 'idle'))
    return windows


def validate(doc):
    require(doc['schema'] == SCHEMA and doc['fit'] is False
            and doc['windows'] == calculate(doc['source']))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    path = parser.parse_args().source
    if path.is_dir():
        source = collect(path)
        doc = dict(schema=SCHEMA, fit=False, source=source,
                   clock='PC CLOCK_MONOTONIC ns relative to GET begin per window',
                   times=['submit_end_ns','recv_end_ns','sink_end_ns'],
                   md='512-byte sector delta across edges. Member order sdb,sdc.',
                   cpu='guest /proc/stat ticks user nice system idle iowait irq softirq steal',
                   ram='guest tmpfs,noswap. rights=[uid,gid,mode], files=[device,bytes,mode]',
                   windows=calculate(source))
        print(json.dumps(doc, sort_keys=True, separators=(',', ':')))
    else:
        doc = json.loads(path.read_text())
        validate(doc)
        for w in doc['windows']:
            print(json.dumps({k:v for k,v in w.items() if k not in ('delivery_gaps_ns','rows')}))


if __name__ == '__main__':
    main()
