"""HW-TX-01. Offline archive audit and independent discrete-credit sensitivity."""
import argparse
import hashlib
import json
from pathlib import Path
import re


def check(ok, label):
    if not ok:
        raise ValueError(label)


def pinned(path, digest):
    data = path.read_bytes()
    check(hashlib.sha256(data).hexdigest() == digest, path.name)
    return data


def clocks(evidence, archive):
    receipts = json.loads(pinned(evidence/'eth06/char-94-v1/receipts.json',
        '13c29e0e3b6ecaa78385ac545103e32f141f06aa66acac0fbf3aeb48743c3c5d'))
    check(receipts['one_boot'] is True, 'R4 boot')
    rows = []
    for case in receipts['originals']:
        folder = archive / case['id']
        manifest = json.loads(pinned(folder/'manifest.json', case['manifest_sha256']))
        admitted = {c['position'] for c in case['cases'] if c['status'] == 'complete'}
        for name, digest in sorted(manifest.items()):
            match = re.fullmatch(r'(\d\d)/cache91-(ge[01])\.raw', name)
            if not match:
                continue
            position, port = match.groups()
            check(int(position) in admitted, 'status')
            head = pinned(folder/name, digest).splitlines()[0].split()
            check(len(head) == 8 and head[0] == b'cache91-v1', 'cache91')
            rows.append(dict(position=int(position), port=port, sha256=digest,
                             t_clk_Hz=int(head[5]), ticks_per_jiffy=int(head[6]), HZ=int(head[7])))
    validate(rows)
    return rows


def validate(rows):
    expected = {(i, p) for i in [2,4,5,6,*range(8,28),29] for p in ('ge0','ge1')}
    check(len(rows) == len(expected) and {(r['position'],r['port']) for r in rows}
          == expected, 'paired headers')
    check(all((r['t_clk_Hz'], r['ticks_per_jiffy'], r['HZ']) == (200000000,2000000,100)
              and re.fullmatch('[a-f0-9]{64}', r['sha256']) for r in rows), 'clock fields')


def request(clock, mtu, bps=10**9, burst=1 << 24):
    rate = min(1023, (bps//1000)*64//(clock//1000))
    cap = min(65535, (burst+255)//256)
    return dict(rate=rate, rounded_mtu_blocks=min(63,(mtu+255)//256), capacity_blocks=cap,
                queue_initial=hex(rate << 14), queue_config=hex((cap << 10) | rate))


def discrete(offer, phase, overhead, cap=16384):
    # 6281 hypothesis, TCLK=200 MHz, refill every 8 cycles in units of 1/64 B.
    # Port 900 Mbit/s, q0 at line rate with ample credit. Same D256 geometry as OPT-02.
    quantum = request(200000000, 1500, 900000000)['rate']
    threshold = 6 * 256 * 64
    check(cap % 256 == 0 and cap*64 > threshold, 'capacity')
    credit = cap*64
    now = payload = train = peak = 0
    for remaining in [252*1024] + [256*1024]*31 + [4096]:
        ready = payload*10**9//(offer << 20) if offer else 0
        while remaining:
            ticks = (now+phase)//40
            needed = max(0, (threshold-credit)//quantum+1)
            start = max(now, ready, (ticks+needed)*40-phase)
            if start > now:
                train = 0
            at_start = (start+phase)//40
            credit = min(cap*64, credit+(at_start-ticks)*quantum)
            check(credit > threshold, 'eligibility')
            size = min(1448, remaining)
            now = start + (size+90)*8
            credit = min(cap*64, credit-(size+overhead)*64+((now+phase)//40-at_start)*quantum)
            remaining -= size
            payload += size
            train += size
            peak = max(peak, train)
    check(payload == 8 << 20, 'payload')
    return now, peak


def run(rows, frames):
    validate(rows)
    clock = rows[0]['t_clk_Hz']
    result = dict(boot_count=1, headers=len(rows), t_clk_Hz=clock,
                  linux_request_if_mtu1500=request(clock,1500),
                  live_layout=None, register_readback=None, sensitivity=[])
    for offer in [90, None]:
        ref = [x for x in frames['simulated'] if x['offer_MiB_s']==offer and
               x['batch_KiB']==256 and x['queue']==[1000,16384] and x['TSO_max']==22 and
               x['tclk_Hz']==clock and x['port']==[900,16]][0]
        for extra in [90,66]:
            # All distinct 1 ns phases modulo 40 ns for integer-ns frame boundaries.
            runs = [discrete(offer, phase, extra) for phase in range(40)]
            ns, peak = zip(*runs)
            if extra == 90:
                check(max(abs(t-ref['duration_ns']) for t in ns)<=40, 'fluid vs discrete')
            result['sensitivity'].append(dict(offer_MiB_s=offer, debit_overhead_B=extra,
                    duration_ns=[min(ns),max(ns)], train_B=[min(peak),max(peak)]))
    return result


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('evidence', type=Path)
    p.add_argument('--archive', type=Path, help='private ETH-06 b/f6-94-characterize')
    args = p.parse_args()
    base = args.evidence/'hw-tx-01/v1'
    if args.archive:
        print(json.dumps(clocks(args.evidence,args.archive), indent=2, sort_keys=True))
    else:
        meta = json.loads((base/'manifest.json').read_text())
        data = json.loads(pinned(base/'clocks.json',meta['attachments']['clocks.json']))
        model = Path(__file__).resolve().parents[1]/'opt02/tx/frames.json'
        frames = json.loads(pinned(model,meta['sources']['frames']['sha256']))
        print(json.dumps(run(data,frames), indent=2, sort_keys=True))
