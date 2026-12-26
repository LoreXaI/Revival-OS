# SPDX-License-Identifier: GPL-3.0-or-later
"""Project an archived Linux trace after independent custody and digest checks."""
import csv
from hashlib import sha256
import re

from . import require
from .depth import SIZE, reader

HEADER = ('start_ns,end_ns,event,seq,offset,length,result,credit_pre,credit_post,'
          'status,stat_ns,file_bytes,max_read,cipher_id').split(',')


def project(raw, *, name, trace_sha256, digest):
    require(sha256(raw).hexdigest() == trace_sha256, 'trace pin')
    lines = list(csv.reader(raw.decode('ascii').splitlines(), strict=True))
    require(len(lines) == 31 and lines[0] == HEADER, 'frame')
    rows = []
    last = 0
    for line in lines[1:]:
        require(len(line) == len(HEADER), 'columns')
        row = dict(zip(HEADER, line))
        for field in HEADER:
            if field != 'event':
                require(re.fullmatch(r'-?[0-9]{1,19}', row[field]), 'integer')
                row[field] = int(row[field])
        require(last <= row['start_ns'] <= row['end_ns'] <= row['stat_ns']
                and row['status'] == 0, 'clock or status')
        last = row['end_ns']
        rows.append(row)
    begin, end = rows[0], rows[-1]
    require(begin['event'] == 'begin' and end['event'] == 'end'
            and begin['file_bytes'] == 0 and begin['length'] == end['length']
            == end['result'] == end['file_bytes'] == SIZE, 'incomplete')
    eligible, sub, recv, sink = [
        [r for r in rows if r['event'] == kind]
        for kind in ('eligible', 'submit', 'recv', 'sink')]
    seq = list(range(1, 8))
    recv.sort(key=lambda r: r['seq'])
    require(len(eligible) == len(sink) == 7 and [a['seq'] for a in sub]
            == [a['seq'] for a in recv] == seq, 'request count')
    for a, b, c in zip(sub, recv, sink):
        require(a['offset'] == b['offset'] == c['offset']
                and a['length'] == b['length'] == c['length'] == b['result'] == c['result']
                and c['file_bytes'] == c['offset'] + c['length'], 'geometry')
    def marks(part):
        return [r['end_ns'] - begin['start_ns'] for r in part]

    def constant(field):
        values = {r[field] for r in sub + recv}
        require(len(values) == 1, 'service changed')
        return values.pop()
    result = dict(id=name, digest=digest, trace_sha256=trace_sha256,
                  duration_ns=marks([end])[0], window_B=begin['result'],
                  lengths=[a['length'] for a in sub], offsets=[a['offset'] for a in sub],
                  cipher_id=constant('cipher_id'), max_read=constant('max_read'),
                  eligible=len(eligible), blocked=0,
                  min_credit=min(a[k] for a in sub for k in ('credit_pre', 'credit_post')),
                  submit=marks(sub), recv=marks(recv), sink=marks(sink))
    reader(result)
    return result
