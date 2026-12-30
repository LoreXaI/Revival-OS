"""Reconcile GE1 RX84 traces from the private archives, without remote access."""
import hashlib
import json
from pathlib import Path
import sys

from ge1frame import frame
from pauses import rx_trace, tx_trace
from replay import parse, require
from ring import RINGS, paired
from transport import segments


def pin(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def export(folder, peer, positions):
    closure = json.loads((folder/'closure.json').read_bytes())
    require(all(closure[k] is True for k in ('restored', 'retired', 'original_binding_matches')), 'return')
    events = [r.split() for r in (folder/'nas-events').read_text().splitlines()]
    require(events[-1][0] == closure['final'] and events[-2][0] == 'RESTORED', 'terminal')
    drained = [(int(r[2])-1, int(r[3])) for r in events if r[0] == 'DRAINED']
    rows = []
    for i in positions:
        cap = RINGS[i//2]
        mode = ('free', 'burst')[i%2]
        raw = folder/f'nas-rx.{i}'
        marker = (folder/f'nas-rx.{i}.rc').read_text().split()
        pre = (folder/f'nas-rx.{i}.prepared').read_text().split()
        require(pre[0] == 'ge1-prepared-v1' and marker[0] == 'ge1-rx-v1' and
                marker[1:6] == pre[1:] and marker[4:] == [str(i), str(cap), '0', pin(raw)], 'scope')
        result, record = raw.read_text(encoding='ascii').splitlines()
        rx = json.loads(result)
        stats = parse(rx, 'full')
        require(stats['timing_eligible'], 'major fault')
        prefix, start, end = record.split()
        require(prefix == 'TCPINFO', 'socket')
        info = {k: {'raw_hex': v} if v != '-' else None
                for k, v in [('before', start), ('after', end)]}
        frames = [folder/f'nas-frame.{i}.{side}' for side in ('before', 'after')]
        edge = frame(*frames)
        require((edge['index'], edge['cap']) == (i, cap), 'frame')
        path = peer/f'{i:02}-{mode}.tx.json'
        tx = json.loads(path.read_bytes())
        require(marker[1][:8] == tx['session_prefix'], 'peer')
        joint = paired(tx, rx, i)
        tcp = segments(tx, info)
        batch = [t-tx['begin_ns'] for t in tx.get('batch_start_ns', [])]
        require(not batch or min(b-a for a,b in zip(batch,batch[1:])) >= 10000000, 'pacing')
        # No addresses, identifiers, network configuration or raw system logs.
        for key in ('TcpExt', 'Tcp', 'Udp'):
            edge[key] = {k:v for k,v in edge[key].items() if v or k in (
                'TCPBacklogDrop','TCPRcvQDrop','TCPOFOQueue','TCPDSACKOldSent','TCPLossProbes',
                'TCPTimeouts','TCPZeroWindowDrop','TCPToZeroWindowAdv','TCPFromZeroWindowAdv')}
        rows.append(dict(index=i, cap=cap, mode=mode, drained=(i, cap) in drained,
                         sha256=[pin(p) for p in (raw, *frames, path)], stats=stats,
                         edge=edge, sender=tcp['sender'], enqueue=tcp['enqueue'], receiver=tcp['receiver'],
                         peer_tcp_ext={k:v for k,v in tcp.get('peer_TcpExt',{}).items()
                                       if k.startswith(('TCPLoss','TCPDSACK','TCPTimeout','TCPSpurious',
                                                        'TCPToZero','TCPFromZero','TCPZero','TCPFastRetrans'))},
                         rx=rx_trace(rx), tx=tx_trace(tx), starts=batch, cadence_ms=joint.get('batch_ms')))
    require(drained == [(r['index'], r['cap']) for r in rows if r['drained']], 'drained order')
    return dict(rows=rows, terminal=closure['final'],
                pins={name:pin(folder/name) for name in ('closure.json','nas-events','nas-hooks.log')})

if __name__ == '__main__':
    folder, peer = map(Path, sys.argv[1:3])
    print(json.dumps(export(folder, peer, range(*map(int, sys.argv[3:]))), sort_keys=True))
