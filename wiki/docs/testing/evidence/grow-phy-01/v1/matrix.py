"""Reproduce the two-profile summary directly from the three sanitized series."""
import json, statistics, pathlib
root=pathlib.Path(__file__).parent
def read(n):
    rows=json.loads((root/(n+'.json')).read_text())['rows']
    assert all(r['verified'] for r in rows if r['profile'] != 'P1')
    return rows
old=read('G512-rsync')
g=read('G512-clean')
e=read('E256')
def profile(rows,n):
    return [r for r in rows if r['profile']=='P'+str(n)]
def avg(rows,key):
    return statistics.mean(r[key] for r in rows)
def table(keys):
    for n in range(1,11):
        a=profile(g,n) or profile(old,n)
        b=profile(e,n)
        result=[f'P{n}',str(len(a))+'/'+str(len(b))]
        for key in keys:
            x,y=avg(a,key),avg(b,key)
            result.append(f'{x:.2f} → {y:.2f} ({100*(y/x-1):+.1f}%)')
        print('| '+' | '.join(result).replace('.',',')+' |')
if __name__=='__main__':
    table(['MiB_s','after32_MiB_s','p99_ms'])
    print()
    table(['reads','busy_ms_MiB','first_ms'])
