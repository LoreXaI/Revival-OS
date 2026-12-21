"""Cross-check both binary exports with the ARM writer over two ports."""
from pathlib import Path
import json
import sys
import hashlib
from poll_decode import capture
from decode_v2 import decode, header


def check_banks(n, ring):
    meta = Path("events.txt").read_bytes().splitlines(True)
    rows = []
    for i in [0, 1]:
        p = Path(f'bank{i}.bin').read_bytes()
        e = Path(f'bank{i+2}.bin').read_bytes()
        rep = capture(Path(f'bank{i}.txt').read_text(), p, n, bool(ring))
        info = header(meta[i])
        ev = decode(e, info)
        assert not rep['fit_allowed'] and not ev['fit_allowed']
        assert rep['bank'] == info['port'] == i
        assert rep['seen'] == n+13 and rep['lost'] == 13
        assert rep['saved'] == info['saved'] == n
        assert rep['polls'][0]['poll_id'] == (14 if ring else 1)
        assert rep['polls'][-1]['poll_id'] == (n+13 if ring else n)
        assert info['seen'] == (n+13)*5+34-2*i and info['trigger']
        assert len(ev['retransmit_pairs']) == (1 if ring and not i else 0)
        assert len(ev['events']) == n
        assert b'\xda'*8 not in e
        rows.append(dict(port=i, poll_B=len(p), event_B=len(e),
                         polls_sha256=hashlib.sha256(p).hexdigest(),
                         events_sha256=hashlib.sha256(e).hexdigest(),
                         polls_lost=13,events_lost=info['lost'],
                         pairs=len(ev['retransmit_pairs'])))
        del rep, ev
    return rows

if __name__ == '__main__':
    print(json.dumps(check_banks(*map(int, sys.argv[1:])), sort_keys=True))
