# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent byte and operation counts for complete, aligned READ responses."""
import csv
from hashlib import sha256
from pathlib import Path
import sys

CAPS = (122880, 130560, 131040, 131072, 131216, 135168)
SIZES = (256, 1024, 2048, 8192)
PROFILES = [(m, cap) for m in ('direct', 'split144', 'iov') for cap in CAPS]
PROFILES.append(('iov_first128', 131216))
EVIDENCE = Path(__file__).resolve().parents[5] / 'wiki/docs/testing/evidence/eth06/f6-86-v1'


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def rows(path):
    with path.open(newline='') as stream:
        return [{k: v if k in ('mode', 'entry', 'test', 'outcome') else int(v)
                 for k, v in row.items()} for row in csv.DictReader(stream)]


def lots(amount, first, rest):
    q, r = divmod(amount-first, rest)
    return [first]+q*[rest]+([r] if r else [])


def expected(mode, cap, kib, afalg):
    payload = kib*1024
    aligned = mode == 'iov_first128'
    rest = 131072 if aligned else cap
    c = lots(payload+144, 144 if mode == 'split144' else cap, rest)
    e = lots(payload+96, 131168 if aligned else cap, rest)
    gather = 0 if mode.startswith('iov') else c[0]-64
    calls = len(c)+len(e) if afalg else 0
    return dict(mode=mode, read_KiB=kib, batch_B=cap, message_B=payload+80, entry='read',
                cbc=len(c), ecb=len(e), cbc_B=sum(c), ecb_B=sum(e), max_B=max(c+e),
                gather_B=gather, inplace_B=payload+80, workspace_wipe_B=cap+32,
                first_cbc_B=c[0], first_ecb_B=e[0], last_cbc_B=c[-1], last_ecb_B=e[-1],
                setup=6*afalg, accept=2*afalg, send=calls, recv=calls, close=4*afalg,
                first_iov=4 if mode.startswith('iov') else 1, borrowed_B=payload+80-gather)


def check(root):
    for stem, old, pin in (
            ('ops', 's1-host.csv', '4b4bd0721807063330700dcb340a501bf659550ac7bdc3001c3ef1b0818a03de'),
            ('arm', 's1-arm.csv', '7acfea60f463e8617b457585def77825398e85dc518b1b726f47c42ff95ef9d4')):
        afalg = stem == 'ops'
        tests = rows(root/(stem+'.csv'))
        need(tests == [expected(m,b,k,afalg) for m,b in PROFILES for k in SIZES], stem+' costs')
        need(sha256((EVIDENCE/old).read_bytes()).hexdigest()==pin, 'historical input')
        base = [r for r in rows(EVIDENCE/old) if r['message_B']-80 in [k*1024 for k in SIZES]]
        need(len(base)==len(SIZES), 'historical controls')
        for r, b in zip(tests[:len(base)], base, strict=True):
            need({k:r[k] for k in b}==b, 'historical Direct')
        faults = rows(root/(stem+'-faults.csv'))
        need(faults == [dict(mode=m,batch_B=b,known_answers=2,unaligned=3,declines=19,
                             small=1,aborts=7,accept_errors=2*afalg,
                             concurrent=int(b==122880 or m=='iov_first128'))
                        for m,b in PROFILES], stem+' fault coverage')
    cases = ('send_eintr','recv_eintr','limited_sndbuf')
    for row,(m,b,t) in zip(rows(root/'pressure.csv'),
                            ((m,b,t) for m,b in PROFILES for t in cases), strict=True):
        reduced = t=='limited_sndbuf'
        op = 2 if reduced and m=='split144' else 1
        size = 144 if m=='split144' and op==1 else b
        if reduced:
            need(0 < row['sndbuf_B'] < size and 0 < row['sent_B'] < size, 'short send')
        else:
            need(row['sndbuf_B']==0 and row['sent_B']==(-1 if t=='send_eintr' else size), 'EINTR')
        need((row['mode'], row['batch_B'], row['test'])==(m,b,t) and row['target_op']==op and
             row['requested_B']==size and row['send']==op and row['recv']==op-(t!='recv_eintr')
             and row['outcome']=='discard', 'one attempt only')
    print('PASS 76 READs for each path, 19 profiles, 57 AF_ALG controls, 8 historical checks')


if __name__ == '__main__':
    check(Path(sys.argv[1]))
