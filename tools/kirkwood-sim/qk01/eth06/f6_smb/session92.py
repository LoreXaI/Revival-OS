# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize already admitted D sessions. Keep CPU intervals and TCP scopes distinct."""
import csv

from .delivery92 import project
from ..observer.app_v2 import counters
from ..observer.cumulative.session import measure
from ..sustained import MIB, require


def summary(raw, tree, *, worker, endpoints, negotiation, **plan):
    r = project(raw, tree, **plan)
    cap = r['max_read']
    require(negotiation['dialect'] == '3.1.1' and negotiation['server_requires_signing']
            and negotiation['multi_credit'] and negotiation['negotiated_read_write_trans'][0] == cap,
            'negotiation')
    start = int(next(csv.DictReader(raw.decode('ascii').splitlines()))['start_ns'])
    end = start + r['duration_ns']
    require(worker['verified'] and worker['period_hz']==100 and endpoints['status']=='complete'
            and endpoints['exit_codes']=={'nas':0,'pc':0}, 'coverage')
    cpu = measure(1, worker['boundaries'], [dict(start_ns=start,end_ns=end)])['first']
    first,last = endpoints['rows']
    system = counters(first['nas']['system'], last['nas']['system'], start, end)
    net = {}
    for side in ('nas','pc'):
        before, after = first[side]['tcp'], last[side]['tcp']
        require(all(before[k]==after[k] for k in ('cookie','inode','local_port','peer_port'))
                and all(v[k]==0 for v in (before,after) for k in ('wqueue','rqueue')), 'socket')
        changes = {}
        for k in ('data_segs_out','bytes_acked','bytes_received','total_retrans',
                  'bytes_retrans','dsack_dups','rcv_ooopack','total_rto','total_rto_recoveries'):
            if before.get(k) is None or after.get(k) is None:
                changes[k] = None
            else:
                changes[k] = after[k]-before[k]
                require(changes[k]>=0,'TCP counter reset')
        net[side] = changes
    m = r['sink_metrics']
    return dict(id=r['id'], trace_sha256=r['trace_sha256'], tree_sha256=r['tree_sha256'],
                cap_B=cap, window_B=r['window_B'], reads=r['eligible'], peak_reads=r['max_depth'],
                credit_floor=r['min_credit'], app_ns=r['duration_ns'], MiB_s=r['mean_MiB_s'],
                first_ns=m['first_delivery_ns'], max_between_ns=r['max_between_sinks_ns'],
                max_gap_ns=m['longest_gap_ns'], gap_p99_ns=r['gap_p99_ns'],
                callback_p99_ns=r['callback_p99_ns'], callback_max_ns=r['callback_max_ns'],
                count_ge_500ms=m['count_ge_500ms'], minima=m['minima'],
                worker=cpu, system_wider=system, tcp=net, fit_allowed=False)


def abba(rows):
    """Report each 1 MiB minus 8 MiB difference in matched order. No winner by average."""
    require([r['id'] for r in rows] == ['eth06-f6-92-d-'+suffix for suffix in ('a8','b1','b2','a2')]
            and len({r['trace_sha256'] for r in rows})==4, 'order or reuse')
    for r, k in zip(rows, (8,1,1,8)):
        require(r['cap_B']==r['window_B']==k*MIB and r['peak_reads']==1, 'geometry')
    def fields(r):
        return dict(max_gap_ns=r['max_gap_ns'], max_between_ns=r['max_between_ns'],
                    first_ns=r['first_ns'], MiB_s=r['MiB_s'],
                    min_1s_MiB_s=r['minima']['1']['MiB_s'] if r['minima']['1'] else None,
                    min_5s_MiB_s=r['minima']['5']['MiB_s'] if r['minima']['5'] else None,
                    worker_ms=r['worker']['worker_ms'], wider_busy_ns=r['system_wider']['busy_ns'],
                    retrans=r['tcp']['nas']['total_retrans'])
    a,b,c,d = map(fields, rows)
    return [{k:y[k]-x[k] if None not in (x[k],y[k]) else None for k in x}
            for x,y in ((a,b),(d,c))]
