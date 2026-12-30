"""Rebuild the H3 campaign and screen the two diagnostic kits offline."""
import argparse
from hashlib import sha256
from pathlib import Path
import subprocess
import tempfile

from dataset import decode
from diagv3 import observations as h3
from diagv3.timing import check
from . import cb128, ethernet, memory, readahead, resolution

HERE = Path(__file__).resolve().parent
BASE = ethernet.EVIDENCE / 'h3-timing/v1'
RESULT = ethernet.EVIDENCE / 'sim09/v1'


def digest(raw):
    return sha256(raw).hexdigest()


def guest(pins):
    def load(name):
        return decode(h3.source('diag-v3-rx/v2/'+name+'.json', pins, memory.GUEST))
    c, e, p = load('checks'), load('ext4'), load('pressure')
    def require(key, pairs):
        check(pairs and all(tuple(r[:2]) == memory.CASES[key][:2] for r in pairs), key)
    for k, part, key in [('pair','first','tmpfs_first'), ('pair','rewrite','tmpfs_rewrite'),
                         ('mixed','first','tmpfs_seed')]:
        require(key, [r['stats'] for r in c['tmpfs'][k]['rows']
                      if r['mode'] == 23 and r['part'] == part])
    for part in ('first','rewrite'):
        require('ext4_'+part, [r['counters'] for r in e['cases']['g3']['rows']
                               if r['mode'] == 25 and r['phase'] == part])
    for k, key in [('load2','ext4_overlap'), ('load3','ext4_held')]:
        require(key, [r['overlap'] for r in c['ext4'][k]['passes'] if r['mode'] == 25])
    for k in ('ab','ba'):
        require('tmpfs_pressure', [r['stats'] for r in p['runs'][k]['passes'] if r['mode'] == 23])
    path = 'diag-v3/grow512/guest.json'
    raw = (ethernet.EVIDENCE/path).read_bytes()
    pins[path] = digest(raw)
    runs = decode(raw)['guest']
    for case, token in [('local','grant=40 first=4128'), ('nfs','grant=22 first=6528'),
                        ('boundary','remaining=160 grants=47')]:
        check(any(token in line for line in runs[case]['lines']), case)
    return {k:[s for s in r['lines'] if 'RA mode=3' in s or 'BOUNDARY ' in s]
            for k,r in runs.items()}


def background(data):
    q = resolution.quiet(data['idle'])
    ctl = decode((HERE/'edges.json').read_bytes())
    check(ctl['kernel']==data['profile']['notes'] and ctl['worker'].startswith('78cc266f')
          and ctl['disks_unchanged'] and ctl['worker_identity_stable']
          and ctl['tcp_other']==0 and len(ctl['edges'])==5, 'background identity')
    for row, a, b in zip(q['intervals'],ctl['edges'],ctl['edges'][1:]):
        for key in ('intr','ctxt','softirq'):
            row[key] = b[key]-a[key]
        for key, n in [('worker_ticks',4),('ge0_bytes',2)]:
            check(len(b[key])==len(a[key])==n,'counter shape')
            row[key] = [y-x for x,y in zip(a[key],b[key])]
        check(min(row['intr'], row['ctxt'], row['softirq'], *row['worker_ticks'],
                  *row['ge0_bytes'])>=0, 'counter reset')
    check((q['raw']['busy_ticks'],q['raw']['total_ticks'])==(692,12045), 'window')
    q['units'] = dict(worker_ticks=['utime','stime','cutime','cstime'],ge0_bytes=['RX','TX'],
                      intr='count',ctxt='count',softirq='count')
    q['worker_and_children_included'] = True
    q['cpu_cycles'] = None
    return q


def rebuild(path):
    ref = (BASE/'manifest.json').read_bytes()
    check(digest(ref)=='e1c64266ccc6c97552fb4e2e2c342b9a5f573bac8f39598ad2b51fdf5e05239a', 'H3 edition')
    base = decode(ref)
    h3.generate(path, HERE/'closed.json')
    folder = path/'v1'
    meta = decode((folder/'manifest.json').read_bytes())
    check(not meta['dirty'] and meta['code']==base['code'], 'use a clean simulator checkout')
    data = {}
    for name, old in base['attachments'].items():
        raw = (folder/name).read_bytes()
        check((name=='idle.json') == (digest(raw)!=old), 'unexpected H3 delta '+name)
        data[Path(name).stem] = decode(raw)
    pins = {'h3-timing/v1/manifest.json':digest(ref), ethernet.SOURCE:ethernet.SHA,
            'campaign/manifest.json':digest((folder/'manifest.json').read_bytes())}
    for name in ('closed.json','edges.json','PLAN.md'):
        pins['sim09/'+name] = digest((HERE/name).read_bytes())
    grants = guest(pins)
    tx = dict(guard=resolution.guard(data,pins), ethernet=ethernet.evaluate(data))
    check(tx['guard']['eligible']==tx['ethernet']['observed']['guard_read_opportunities'], 'guard count')
    ra = dict(physical_delta=resolution.storage(data), guest=grants, markers=readahead.evaluate(data))
    rx = dict(cb128=cb128.evaluate(data), memory=memory.evaluate(data))
    results = {'tx.json':tx,'read.json':ra,'rx.json':rx,'idle.json':background(data)}
    results['idle.json']['sensitivity'] = resolution.sensitivity(
        results['idle.json'], tx['guard'], rx['memory'])
    files = {k:h3.render(v) for k,v in results.items()}
    files.update({k:(HERE/k).read_bytes() for k in ('closed.json','edges.json')})
    rev = subprocess.check_output(['git','log','-1','--format=%H','--','sim09',
        'asym01/dma/dma.py','txreclaim01/model.py','txreclaim01/race.py','diagv3/rx.py'], text=True).strip()
    out = dict(topic='sim09',version='v1',code=rev,fit_allowed=False,
               dataset_id=meta['dataset_id'],previous=base['dataset_id'],
               sources=pins, private_sources=decode(files['edges.json'])['sources'],
               reproduce='tools/kirkwood-sim: python3 -B -m sim09 --verify',
               attachments={k:digest(v) for k,v in files.items()})
    files['manifest.json'] = h3.render(out)
    files['SHA256SUMS.txt'] = ''.join(f'{digest(v)}  {k}\n' for k,v in sorted(files.items())).encode()
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--verify', action='store_true')
    mode.add_argument('--out', type=Path, help='new external directory for campaign and extracts')
    args = parser.parse_args()
    if args.verify:
        with tempfile.TemporaryDirectory() as work:
            files = rebuild(Path(work))
        check(set(files)=={p.name for p in RESULT.iterdir()}, 'files')
        for name, content in files.items():
            check((RESULT/name).read_bytes()==content, name)
        print('SIM-09 OK')
    else:
        args.out.mkdir(parents=True)
        files = rebuild(args.out/'h3')
        folder = args.out/'v1'
        folder.mkdir()
        for name, content in files.items():
            (folder/name).write_bytes(content)


if __name__ == '__main__':
    main()
