"""One software queue. Static thought experiment, no hardware operations."""
from itertools import product
from pathlib import Path
import json
from replay import check

SOURCE='8686333b897d10e6ce4a6503f9dad0fc454e607c0fff950aa093466bda5b342a'


def collect(hw, cause, extended, active):
    # Acknowledge in hardware numbering. Only owned events reach software.
    owned=1<<hw
    end=(cause>>19)&owned
    done=extended&owned
    return (int(bool(end & ~active)), int(bool(done)),
            (cause>>2)&255, bool(extended&0x110000))


def poll(end,done,rx,link,refill,tx_credit,refill_credit,oom):
    # H3, first action after collect, normal nonzero budget.
    if link:
        return 'link',None
    mask=end|rx|(done if tx_credit else 0)|(refill if refill_credit and not oom else 0)
    if not mask:
        return ('defer' if done or (refill and not oom) else 'idle'),None
    i=mask.bit_length()-1
    if end&(1<<i):
        return 'kick',i
    if tx_credit and done&(1<<i):
        return 'reclaim',i
    if rx&(1<<i):
        return 'rx',i
    return 'refill',i


def run():
    historical=Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/sim07c/v1/mac.json'
    rows=json.loads(historical.read_bytes())
    check(len(rows)==14 and all(s[k][n]==0 for s in rows for k in ('before','after')
                                for n in ('fc_sent','good_fc_received','bad_fc_received')),'flow')
    total=0
    for end,done,active,rx,link,refill,tc,rc,oom,noise in product(
            range(2),range(2),range(2),(0,1,2,255),(0,0x10000,0x100000,0x110000),
            (0,1,2,255),range(2),range(2),range(2),(0,255)):
        expected=(int(end and not active),done,rx,bool(link))
        for hw in [0,2]:
            stray=noise&~(1<<hw)
            state=collect(hw,((end<<hw|stray)<<19)|(rx<<2),link|done<<hw|stray,active<<hw)
            check(state==expected,'mask')
            decision=poll(*state,refill,tc,rc,oom)
            check(decision==poll(*expected,refill,tc,rc,oom),'order')
            check(decision[0] not in ('kick','reclaim') or decision[1]==0,'invalid ring')
        total+=1
    check(poll(0,4,0,False,0,1,1,0)==('reclaim',2),'raw event counterexample')
    check(collect(2,1<<21,0,4)[0]==0,'command checked before mapping')
    return dict(driver_sha256=SOURCE,states=total,hardware_indices=[0,2],
                software_indices=[0],raw_hw2_reclaim_index=2,
                zero_pause_edges=2*len(rows),phase='first action only',
                hardware_verified=False)


if __name__=='__main__':
    print(json.dumps(run(),sort_keys=True,indent=2))
