"""Supplementary test-only builds. Reuse the stock health and integrity gates."""
from pathlib import Path
import sys
import json
import hashlib
from reduce import reduce_run, require, group


def evidence(root, name, order):
    run = root/name
    data = reduce_run(root, name, order)
    lines = (run/'run/console').read_text(errors='replace').splitlines()
    data['test_events'] = group(lines,'RXTEST')
    for mod in ('native','nfsd.ko','sunrpc.ko'):
        data[mod]=hashlib.sha256((run/'d16'/mod).read_bytes()).hexdigest()
    return data


if __name__ == '__main__':
    root = Path(sys.argv[1])
    refill = evidence(root, 'refill2', ['20','23'])
    require(refill['test_events'] == ['holes=64','prefix=9','no-progress',
                                      'recovered=67/67 phase=2'], 'actual retry')
    retry = evidence(root, 'retry', ['23'])
    events = retry['test_events']
    require(events[:2] == ['cut=4224 pad=3968', 'close-after-adoption']
            and events.count('retry-same-xid') >= 1
            and events.count('cached-WRITE') >= 1, 'retry/cache events')
    lines = (root/'retry/run/console').read_text(errors='replace').splitlines()
    writes = [s.split() for s in lines if s.strip().startswith('WRITE:')]
    require(len(writes)==1, 'one NFS mount')
    ops, sent, timeouts = map(int,writes[0][1:4])
    require(ops==130 and sent>ops and timeouts==0, 'transport retries')
    retry.update(operations=ops, transmissions=sent, major_timeouts=timeouts)
    require(refill['native']==retry['native']=='e0a0e42e2e44d27d8d14530817686336abfbddd0c5a69136419919a78c54a604',
            'ARM926 guest image')
    print(json.dumps(dict(refill=refill,retry=retry),indent=2))
