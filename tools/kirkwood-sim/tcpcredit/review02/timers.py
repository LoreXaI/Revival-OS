"""Reanalyse only ordinary unpaced R sockets in the four existing TX guest boots."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

BOOTS = ('tx0', 'tx1', 'tx2', 'tx3')
SOURCE = Path(__file__).resolve().parents[4]/'wiki/docs/testing/evidence/tcp-credit-01/v1/guest.json'


def measures(row):
    result = {k:row[k] for k in ('frame_ticks', 'frame_softirq', 'complete_us',
                                'bulk_confirmed_us', 'retrans', 'NET_RX', 'NET_TX')}
    result.update(body_us=row['body']['us'], body_p99_us=row['body']['p99'])
    if 'echo' in row:
        result.update(echo_p99_us=row['echo']['p99'], echo_max_us=row['echo']['maximum'])
    return result


def compare(src):
    raw = src.read_bytes()
    data = json.loads(raw)
    out = {'source_sha256':sha256(raw).hexdigest(), 'boots':{}, 'comparisons':{}}
    for i, key in enumerate(BOOTS):
        hr = i in (1, 2)
        run = out['boots'][key] = dict(hr=hr)
        for group, duel in (('duo',True), ('solo',False)):
            rows = [(j, row) for j,row in enumerate(data[key]) if row['case']=='R'
                    and ('echo' in row)==duel]
            if len(rows) != (4 if duel else 2):
                raise ValueError(f'Unexpected R sample size {key}/{group}')
            for j, r in rows:
                if not (r['resolution_ns']==(1 if hr else 10000000) and
                        r['body']['n']==64 and not r['full'] and not r['pause_ms'] and
                        all(r[k][0]==4294967295 for k in ('before','released','after'))
                        and (not duel or r['echo']['n']==160)):
                    raise ValueError(f'Unexpected R conditions {key}/{j}')
            indices = [j for j,_ in rows]
            a, b = ((0,1) if i<2 else (2,3)) if duel else (0,1)
            if duel and indices[b] != indices[a]+1:
                raise ValueError('Adjacent R pair missing')
            ms = [measures(row) for _,row in rows]
            run[group] = dict(positions=indices, aa_positions=[indices[a],indices[b]],
                              median={k:median(r[k] for r in ms) for k in ms[0]},
                              aa_abs={k:abs(ms[a][k]-ms[b][k]) for k in ms[0]})
    for group in ('duo', 'solo'):
        runs = [r[group] for r in out['boots'].values()]
        contrasts = out['comparisons'][group] = {}
        for k in runs[0]['median']:
            m = [r['median'][k] for r in runs]
            tol = max(r['aa_abs'][k] for r in runs)
            contrasts[k] = dict(medians=m, spread_max=tol, hr_minus_base=[m[1]-m[0],m[2]-m[3]])
    return out


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('guest', nargs='?', default=SOURCE, type=Path)
    print(json.dumps(compare(cli.parse_args().guest), indent=2, sort_keys=True))
