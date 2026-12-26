# SPDX-License-Identifier: GPL-3.0-or-later
"""One active health stream per supervisor, with the original IRQ decoder."""
import re

FRAME = re.compile(
    rb'((?:a=[1-9][0-9]{0,8},[1-9][0-9]{0,18} )?([1-9][0-9]{0,9}) [0-9a-f]{64})'
    rb' spinning=([1-9][0-9]{0,18}),([1-9][0-9]{0,18}),300'
    rb' ([1-9][0-9]{0,18}),([1-9][0-9]{0,18}) ([1-9][0-9]{0,18}),([1-9][0-9]{0,18})'
    rb' (obs=[0-9]+\.[0-9]{2},-,[0-9]+,[0-9]+,[0-9]+)'
)


def decoder(original, diagnostic_decoder, members):
    """Preserve the anchored active decoder, spurious limits and SD1 failures.

    members is the ordered diskseq pair from a separate admission record.
    Instantiate afresh for each window. A refusal terminates the caller's run.
    """
    if (type(members) is not tuple or len(members)!=2 or members[0]==members[1]
            or not all(type(v) is int and v>0 for v in members)):
        raise ValueError('active members')
    base = diagnostic_decoder(original)
    prior = None
    expected = 1

    def receive(raw, channel, seq, key, baseline, previous):
        nonlocal prior, expected
        if channel=='irq':
            return base(raw,channel,seq,key,baseline,previous)
        if channel!='health' or type(raw) is not bytes or len(raw)>=256 or seq!=expected:
            raise ValueError('active transport')
        if b' fail=' in raw:
            sample,row = base(raw,channel,seq,key,baseline,previous)
            if 'failure' not in row:
                raise ValueError('missing refusal')
            return sample,row
        m = FRAME.fullmatch(raw)
        if not m or int(m[2])!=seq:
            raise ValueError('active frame')
        now,pub,x,a,y,b = map(int,m.group(3,4,5,6,7,8))
        if (x,y)!=members or not max(a,b)<=pub<=now or now-min(a,b)>300:
            raise ValueError('active cache')
        current = now,pub,a,b
        if prior and any(v<w for v,w in zip(current,prior)):
            raise ValueError('active regression')
        # Both passed/good pairs are mandatory for the C reader to emit
        # spinning. Preserve the actual stamps and verify age again at obs.
        msg = m[1]+b' passed,good,%d passed,good,%d '%(now-a,now-b)+m[9]
        sample,row = base(msg,channel,seq,key,baseline,previous)
        if 'failure' not in row:
            observed = row['nas_uptime_cs']//100
            if observed<now or observed-min(a,b)>300:
                raise ValueError('active end age')
            row.update(published_s=pub, attributes_s=[a,b], observed_s=now)
            prior = current
            expected += 1
        return sample,row
    return receive
