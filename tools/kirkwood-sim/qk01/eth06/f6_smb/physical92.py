# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only replay of Direct120. Keep actual IDs and interruptions in the ledger."""
import csv
import json
from pathlib import Path
import sys

from .delivery92 import MIB, ZERO, project
from .replay92 import pinned, session
from .session92 import abba
from ..sustained import require

PREFIX = 'eth06-f6-92-d-'
ORDER = ['a8', 'b1', 'b2', 'a2']
FREEZE = '0e2008060f578cc707db0d7d69843264e64cb2c0f190893494855d368335d5b4'


def chunks(cap, sink):
    """Diagnostic only. Time the same six full 8 MiB blocks, then the 1 MiB tail."""
    require(cap in (MIB, 8*MIB) and len(sink) == (7 if cap == 8*MIB else 49)
            and all(a < b for a,b in zip([0] + sink, sink)), 'delivery timeline')
    stride = 8*MIB // cap
    edges = [0] + sink[stride-1:-1:stride] + [sink[-1]]
    times = [b-a for a,b in zip(edges, edges[1:])]
    return dict(full_ns=times[:-1], tail_ns=times[-1])


def proxy_times(projection, frames, origin):
    """Same host clock. Only QD1 permits the submit-to-frame pairing used here."""
    data = [(length-80, start-origin, end-origin)
            for _,kind,length,start,end in frames if kind == 'transform' and length > MIB]
    require(projection['max_depth'] == 1 and
            [n for n,_,_ in data] == projection['lengths'], 'encrypted response shape')
    waits, pump, residual = [], [], []
    previous = 0
    for (_, first, last), sent, recv, sink in zip(data, projection['submit'],
                                                  projection['recv'], projection['sink'], strict=True):
        require(previous <= sent <= first < last <= recv <= sink, 'proxy timeline')
        waits.append(first-sent)
        pump.append(last-first)
        residual.append(recv-last)
        previous = sink
    return dict(submit_to_header_ns=waits, header_to_drain_ns=pump, drain_to_recv_ns=residual)


def compare(rows):
    """Project only the admitted attempts onto their original plan positions."""
    require([r['slot'] for r in rows] == ORDER, 'incomplete order')
    return abba([dict(r, id=PREFIX + r['slot']) for r in rows])


def admitted(root, seal, cap, window):
    """Read an admitted 49 MiB session. Leave default depth empirical."""
    name = root.name
    files = json.loads(pinned(root / "manifest.json", seal))
    def load(leaf):
        return json.loads(pinned(root / leaf, files[leaf]))

    row = session(root, seal, name, cap, window)
    projection = load('projection.json')
    expected = project(pinned(root/'get.csv', files['get.csv']),
                       pinned(root/'read-tree.csv', files['read-tree.csv']),
                       name=name, cap=cap, window=window, digest=ZERO,
                       trace_sha256=row['trace_sha256'], tree_sha256=row['tree_sha256'])
    require(json.loads(json.dumps(expected)) == projection,
            'CSV replay')
    origin = int(next(csv.DictReader(pinned(root/'get.csv', files['get.csv'])
                                     .decode('ascii').splitlines()))['start_ns'])
    proxy = proxy_times(projection, load('wire.json')['lanes']['server_to_client']['frames'],
                        origin) if row['peak_reads'] == 1 else None
    return dict(row, proxy=proxy, delivery_ns=projection['sink'],
                common_8MiB=chunks(cap, projection['sink']), submit_ns=projection['submit'],
                recv_ns=projection['recv'])


def replay(base, ledger):
    rows, excluded = [], []
    common = previous = None
    ids = set()
    for entry in ledger:
        name, seal = entry['id'], entry['manifest_sha256']
        require(name not in ids and len(rows) < 4, 'duplicate or extra attempt')
        ids.add(name)
        root = base / entry['kit'] / name
        require(root.resolve().is_relative_to(base.resolve()) and name.startswith(PREFIX)
                and Path(name).name == name and Path(entry['kit']).name == entry['kit'],
                'archive root')
        files = json.loads(pinned(root / 'manifest.json', seal))

        def load(leaf):
            return json.loads(pinned(root / leaf, files[leaf]))

        gate, report = load('gate.json'), load('result.json')
        plan = gate['plan']
        slot = ORDER[len(rows)]
        cap = (8 if slot.startswith('a') else 1)*MIB
        require(name == gate['session_id'] == report['session_id']
                and gate['a_freeze_sha256'] == FREEZE and gate['authorization'] is True
                and gate['authorizes_load'] is True and gate['bench_stop_confirmed'] is True
                and report['gate_sha256'] == files['gate.json']
                and plan['mode'] == slot and plan['order'] == ORDER
                and plan['prior_sha256'] == previous, 'chain')
        require(plan['cap'] == cap and plan['argv_tail'] == ['-b', str(cap)]
                and plan['security'] == 'SMB3.11 CCM mandatory' and plan['arm'] == 'D'
                and plan['variant'] == 'Direct120' and plan['network'] == 'ge0'
                and plan['gets'] == plan['qd'] == 1 and plan['bytes'] == 49*MIB
                and plan['fixture_sha256'] == ZERO and plan['fit_allowed'] is False,
                'same plan')
        profile = {k: plan[k] for k in (
            'boot_sha256', 'p1_sha256', 'current_boot_sha256', 'daemon_sha256',
            'dso_sha256', 'security', 'cadence_s', 'projector_sha256',
            'guard_manifest_sha256', 'dashboard', 'server_traces')}
        if common is None:
            common = profile
        require(common == profile and report['status'] == entry['status'], 'profile or status')
        if report['status'] == 'interrupted':
            trace = next((f for f in ('get.csv', 'get-prefix.csv') if f in files), None)
            records = None if trace is None else len(pinned(root/trace, files[trace]).splitlines())-1
            excluded.append(dict(id=name, slot=slot, phase=report['phase'],
                                 records=records,
                                 postflight=report['postflight_verified']))
            continue
        row = admitted(root, seal, cap, cap)
        require(row['peak_reads'] == 1, 'QD1 required')
        rows.append(dict(row, slot=slot))
        previous = seal
    return dict(ledger=ledger, excluded=excluded, admitted=rows, fit_allowed=False,
                paired_1_minus_8=compare(rows) if len(rows) == 4 else None)


if __name__ == '__main__':
    print(json.dumps(replay(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_bytes())),
                     indent=2, sort_keys=True, allow_nan=False))
