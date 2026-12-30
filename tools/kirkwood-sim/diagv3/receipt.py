"""Private lab extension of ABI2. Validate modes without inventing MAC reads."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys

HEADER=struct.Struct('<8I4Q')
RECORD=struct.Struct('<QIHH12I')
U32=2**32-1
END=255<<19


def check(ok,why):
    if not ok:
        raise ValueError(why)


def reduce(blob, mode, mask, capacity, ms, decode=None):
    check(mode in (4,8) and not mask & ~451,'selector')
    check(1<=capacity<=65535 and (mask or capacity==1),'capacity')
    check(1<=ms<=30000 and len(blob)>=64,'bounds')
    magic,abi,bits,m,cap,n,lost,reason,start,deadline,end,generation=HEADER.unpack_from(blob)
    check((magic,abi,bits,m,cap)==(0x31305950,2,mask,mode,capacity),'profile')
    check(n<=cap and len(blob)==64*(1+n) and not lost and reason==1,'incomplete')
    check(start<=end<deadline==start+ms*1000000 and generation,'timing')
    prev=start
    counts=Counter()
    for stamp,pid,g,e,*a in RECORD.iter_unpack(blob[64:]):
        check(prev<=stamp<=end,'event order')
        prev=stamp
        check(1<=g<=9 and bits & (1<<(g-1)),'mask')
        check((g,e) not in ((7,10),(7,11)),'checkpoint')
        counts[f'S{g}.{e}']+=1
        if (g,e)==(1,7):
            cause,command=a[2],a[6]
            need=bool(cause & ~2)
            eligible=need and not (cause & END)
            skipped=mode==4 and eligible
            check(command==U32 if skipped else 0<=command<=255 and (need or not command),
                  'command sentinel')
            counts['eligible']+=int(eligible)
            counts['skipped']+=int(skipped)
            counts['command_reads']+=int(need and not skipped)
            counts['end']+=int(bool(cause & END))
            if skipped:
                # The v2 field validator accepts zero for an RX-only sample.
                # This transient copy is discarded. Never pass it to statistics.
                a[6]=0
        if decode is not None:
            decode(g,e,a)
        else:
            check(not n,'need pinned event decoder')
    return dict(sha256=hashlib.sha256(blob).hexdigest(),mode=m,mask=bits,
                elapsed_ns=end-start,margin_ns=deadline-end,
                generation=generation,events=n,counters=dict(counts))


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('capture',type=Path)
    for k in ('mode','mask','capacity','ms'):
        cli.add_argument(k,type=int)
    cli.add_argument('--decoder',type=Path)
    a=cli.parse_args()
    decode=None
    if a.decoder:
        sys.path.insert(0,str(a.decoder.resolve()))
        from events import decode
    print(json.dumps(reduce(a.capture.read_bytes(),a.mode,a.mask,a.capacity,
                            a.ms,decode),sort_keys=True,indent=2))
