"""Export intervals without absolute clocks or network identities."""
import json,sys
from pathlib import Path
from pauses import rx_trace,tx_trace,check
from replay import NET,parse

def extract(first,tail):
    traces=[]
    for i,mode in enumerate(NET,5):
        path=(first if i<11 else tail)/f'{i:02}-{mode}'
        rx,tx=(json.loads(path.with_suffix(suffix).read_bytes()) for suffix in ('.rx.json','.tx.json'))
        parse(rx,mode)
        check(tx['status']=='ok')
        sender=tx_trace(tx)
        traces.append(dict(mode=mode,rx=rx_trace(rx),pc_begin_mod_10ms_ns=tx["begin_ns"]%10000000,mss=sender.pop('mss'),tx=sender))
    return traces

if __name__=='__main__':
    print(json.dumps(extract(*map(Path,sys.argv[1:])),separators=(',',':'),sort_keys=True))
