"""Reduce the recorded ARM926 guest via the 03 and 03B sealed readers."""
import json
from pathlib import Path
import runpy
import sys
import types
from hashlib import sha256

HERE=Path(__file__).resolve().parent
b=runpy.run_path(str(HERE.parent/'raid1-read-03b/reduce.py'))
ref=b['ref']
need=ref['need']
KERNEL='d436ba125f3e627848bf307a1762ee7b9dc0d68dbf7ce2d1b7b0870d23e8d4ef'
NAMES='prefix added used resident mark_resident marked prefix_fail alloc_fail add_fail before after injected partial full no_direct recycled direct_native direct_prefix direct_extra direct_insert direct_fallback lost'.split()

def reduce(folder):
    pins=json.loads((folder/'run/start.json').read_bytes())
    need(pins['boot']['kernel']==KERNEL)
    # Reuse the frozen reader, including all seal, boot, content and VM checks.
    old=b['reduce']
    boot=types.FunctionType(old.__code__,dict(old.__globals__,K5=KERNEL))
    result=boot(folder)
    lines=(folder/'run/console').read_text().splitlines()
    labels=[i for i,l in enumerate(lines) if l.startswith('BEGIN ')]
    for i,d in zip(labels,result['doses'],strict=True):
        end=lines.index('END '+lines[i][6:],i)
        points=ref['rows'](lines[i:end],'RC ')
        need(all(len(a)==len(NAMES)+1 for a in points))
        final=dict(zip(NAMES,points[-1][1:],strict=True))
        need(final['lost']==0 and final['used']+final['recycled']<=final['added'])
        need(final['injected']==int(d['mode'] in (11,12,13,14)))
        if d['mode']==8:
            need(final['no_direct']==0)
        else:
            need(final['no_direct']>=final['added'])
            need(final['direct_extra']==final['direct_insert']==0)
        if 'final' in d:
            need(final['full']+final['partial']==d['final']['grants'])
            need(points[-1][0]==d['kib'])
        need(d['vm']['oom_kill'][0]==d['vm']['oom_kill'][1])
        d['rc']=final
        d['rc_edges']=points
    return result

def summarize(suite,d):
    v=d['vm']
    delta=lambda k: v[k][1]-v[k][0]
    x=d['rc']
    return [suite,d['service'],d['mode'],d.get('kib',0),d.get('guest_MiB_s'),d.get('busy_ticks_MiB'),
            d.get('time_us',{}).get('p99'),d.get('time_us',{}).get('max'),
            sum(r[0] for r in d['read_merge_sector']),d.get('excess_kib'),
            d.get('final',{}).get('grants'),x['partial'],x['added'],x['used'],
            delta('pgscan_direct'),delta('pgscan_kswapd'),delta('allocstall_normal'),
            delta('allocstall_movable'),delta('workingset_refault_file'),
            *[x['direct_'+n] for n in ('native','prefix','extra','insert','fallback')]]

def main(root,out,names):
    out.mkdir(exist_ok=False)
    runs={n:reduce(root/n) for n in names}
    tab=['case path mode KiB MiB_s ticks_MiB p99_us max_us reads excess_KiB grants partial added used direct_scan kswapd_scan stall_normal stall_movable refault_file direct_native direct_prefix direct_extra direct_insert direct_fallback'.replace(' ','\t')]
    for suite,r in runs.items():
        tab += ['\t'.join('-' if x is None else str(x) for x in summarize(suite,d)) for d in r['doses']]
    (out/'doses.tsv').write_text('\n'.join(tab)+'\n')
    (out/'guest.json').write_text(json.dumps(dict(runs=runs,words=ref['WORDS'],rc_edges=['kib']+NAMES,
          units='KiB; time_us; 4 KiB pages; HZ100; 512 B sectors; VM cumulative pairs; direct_* counts try_to_free_pages entries'),
          indent=2,sort_keys=True)+'\n')

if __name__=='__main__':
    main(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:])
