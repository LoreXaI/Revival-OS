#!/usr/bin/env python3
"""Compare whole recorded windows within overlapping logical progress ranges."""
import argparse
import json
from pathlib import Path
from aggregation import compare, interval, need


def interior(frames,lo,hi):
    xs=[r for r in frames if lo<=r['done_KiB']<=hi]
    return None if len(xs)<2 else interval(xs[0],xs[-1])


def regions(inputs):
    out=compare(inputs)
    sets={x['variant']:x['frames'] for x in inputs}
    for key,item in out['regions'].items():
        a,b=key.split('-')
        item['within_common']={}
        if item['intersection_KiB']:
            lo,hi=item['intersection_KiB']
            for tag in a,b:
                item['within_common'][tag]=interior(sets[tag],lo,hi)
        edges=item['matched_edges_KiB']
        item['identical_ranges']={}
        if len(edges)>1:
            for tag in a,b:
                row=interior(sets[tag],edges[0],edges[-1])
                need(row['range_KiB']==[edges[0],edges[-1]],'unmatched progress')
                item['identical_ranges'][tag]=row
    return out['regions']


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('paths',nargs='+',type=Path)
    opt=cli.parse_args()
    print(json.dumps(regions([json.loads(f.read_bytes()) for f in opt.paths]),indent=2,sort_keys=True))
