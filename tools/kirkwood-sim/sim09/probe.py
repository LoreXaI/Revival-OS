"""Run only with the archived candidate decoders on sys.path."""
import json
import sys
sys.path.insert(0,sys.argv[1])
import events
import trace
import periodic
import physical

turn = json.load(sys.stdin)['turns']['ge0-01']
d = turn['doses'][1]
h, rows = trace.unpack(physical.restore(d['trace']))
if not (turn['stderr'] and not turn['complete'] and d['profile']=='obs'
        and d['rx']['mib']==16 and h['mask']==963 and h['lost']==0 and h['reason']==1):
    raise ValueError('GE0 trace')
edges = periodic.edges(d['rx'])
def eligible(row):
    ns, _, g, e, args = row
    if (g,e)!=(1,7):
        return False
    cause = events.decode(g,e,args)
    return bool(cause['rx_mask'] and not cause['tx_end_mask'])

times = [row[0] for row in rows if eligible(row)]
blocks = [sum(a <= t < b for t in times) for a,b in zip(edges,edges[1:])]
print(json.dumps(dict(blocks=blocks, all_events=len(rows), eligible=len(times),
                      steady_ns=edges[-1]-edges[0], mask=h['mask'])))
