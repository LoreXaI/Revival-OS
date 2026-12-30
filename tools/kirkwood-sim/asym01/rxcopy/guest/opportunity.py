"""Cross-check a cheaper veto, code shape and full cycles. No kernel changes."""
import json
from pathlib import Path
import sys


def plan(bits, limit):
    """True for an occupied page. Stop trying after limit consecutive hits."""
    hits = tries = moved = 0
    for cached in bits:
        if limit and hits >= limit:
            break
        tries += 1
        moved += not cached
        hits = hits+1 if cached else 0
    return dict(tries=tries, moved=moved, missed=bits.count(False)-moved)


def shape(h):
    # Only for these word-aligned, long-enough pairs on the CALGN kernel ELF.
    pieces = [(h,0,4096-h),(0,4096-h,h)] if h else [(0,0,4096)]
    rows = []
    for src,dst,n in pieces:
        lead = -dst % 32
        blocks,tail = divmod(n-lead,32)
        rows.append(dict(prefix_B=lead, groups32=blocks, tail_B=tail,
                         src_phase32=(src+lead)%32))
    return rows


def replay(d):
    variants = {}
    for kb in (64,256,512):
        n = kb // 4
        sampled = [r for r in d['count'] if r['profile']==f'{kb}:2:2']
        if [(r['moved'],r['cached']) for r in sampled]!=[(2048,0),(0,2048)]:
            raise ValueError('recheck page outcomes')
        scenarios = dict(new=[False]*n, rewrite=[True]*n,
                         sparse=[True]+[False]*(n-1),
                         sparse2=[True]*2+[False]*(n-2),
                         interleaved=[True,False]*(n//2))
        variants[kb] = {case:{k:plan(bits,k) for k in (0,1,2)}
                        for case,bits in scenarios.items()}
    cycle = {}
    for p in ('256:0:0','256:1:0','256:2:0','256:2:1','256:2:2'):
        q = [r for r in d['pair'] if r['profile']==p]
        if [r['part'] for r in q] != ['first','rewrite']*2:
            raise ValueError('recheck cycle')
        cycle[p] = [{key:sum(r[key] for r in pair) for key in ('wall_ns','busy_ticks')}
                    for pair in (q[:2],q[2:])]
    return dict(per_full_rpc=variants, kernel_simulated_pieces={h:shape(h) for h in (112,128,0)},
                sums_excluding_verification_and_gaps=cycle)


if __name__=='__main__':
    print(json.dumps(replay(json.loads(Path(sys.argv[1]).read_text())),indent=1,sort_keys=True))
