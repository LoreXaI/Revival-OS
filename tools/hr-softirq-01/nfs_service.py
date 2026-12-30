# SPDX-License-Identifier: GPL-3.0-or-later
"""HR-SOFTIRQ-01, NFSv3 N256 in RAM. Riproduzione dell'estratto pubblico v1."""
import json
from pathlib import Path
import sys

MIB = 1 << 20
DOSE = 64 * MIB + 37
RPC = ('READ', 'WRITE', 'COMMIT', 'FSINFO')
COUNTERS = ('operations transmissions extra_transmissions major_timeouts errors '
            'bytes_sent bytes_received queue_ms response_ms execute_ms')


def check(ok, what):
    if not ok:
        raise ValueError(what)


def fields(obj, names):
    check(type(obj) is dict and obj.keys() == set(names.split()), 'campi inattesi')


def unique(items):
    result = dict(items)
    check(len(result) == len(items), 'campo duplicato')
    return result


def natural(x):
    return type(x) is int and x >= 0


def series(seq, size):
    check(type(seq) is list and len(seq) == size and all(map(natural, seq)), 'serie')


def mountstats(data, write):
    fields(data, ' '.join(RPC))
    for op, calls in zip(RPC, (0, 257, 1, 0) if write else (257, 0, 0, 0)):
        row = data[op]
        fields(row, COUNTERS)
        check(all(map(natural, row.values())) and
              row['operations'] == row['transmissions'] == calls and
              row['extra_transmissions'] == row['major_timeouts'] == row['errors'] == 0,
              'bilancio RPC')
        if not calls:
            check(not any(row.values()), 'contatori senza RPC')
    primary = data['WRITE' if write else 'READ']
    check(primary['bytes_sent' if write else 'bytes_received'] >= DOSE, 'byte RPC')
    return {'data': primary, 'commit': data['COMMIT']}


def operation(row, write):
    fields(row, 'client_match delivery_ns fsync_completed fsync_offsets_ns '
                'payload_B process_cpu_ns rpc verification_data_rpc')
    check(row['client_match'] is True and natural(row['payload_B']) and row['payload_B'] == DOSE
          and natural(row['verification_data_rpc']) and row['verification_data_rpc'] == 0,
          'dose o verifica')
    points = row['delivery_ns']
    series(points, 65)
    gaps = [b - a for a, b in zip([0] + points, points)]
    check(min(gaps) > 0, 'clock client')
    full = sorted(gaps[:64])
    dist = {f'p{p}': full[(64*p-1)//100] for p in (50, 95, 99)}
    dist.update(min=full[0], max=full[-1], mean=sum(full)/64)
    delivered = elapsed = points[-1]
    check(natural(row['process_cpu_ns']), 'CPU client')
    sync = wait = None
    if write:
        series(row['fsync_offsets_ns'], 2)
        start, elapsed = row['fsync_offsets_ns']
        check(row['fsync_completed'] is True and delivered <= start < elapsed, 'fsync')
        wait, sync = start - delivered, elapsed - start
    else:
        check(row['fsync_completed'] is row['fsync_offsets_ns'] is None, 'fsync in lettura')
    return dict(delivery_ns=delivered, before_fsync_ns=wait, fsync_ns=sync,
                wall_ns=elapsed, wall_MiB_s=round(DOSE * 1e9 / (MIB * elapsed), 6),
                full_1MiB_ns=dist, tail_37B_ns=gaps[-1], process_cpu_ns=row['process_cpu_ns'],
                mountstats=mountstats(row['rpc'], write))


def replay(samples):
    fields(samples, '01 02')
    result = {}
    for key in ('01', '02'):
        accepted = key == '02'
        row = samples[key]
        fields(row, 'stage_rc client_session_ok stderr_lf restored retired final same_inode '
                    'server_pre_match server_post_match server_window read write')
        series(row['stage_rc'], 4)
        check(not any(row['stage_rc']) and all(row[name] is True for name in
              ('client_session_ok', 'stderr_lf', 'restored', 'retired', 'same_inode', 'server_pre_match')),
              'ricevute incomplete')
        outer = row['server_window']
        if accepted:
            check(row['final'] == 'FINAL_OK' and row['server_post_match'] is True, 'manca conferma')
            expected = dict(READ=258, WRITE=257, COMMIT=1, read_B=DOSE+65,
                            write_B=DOSE, tcp_retrans_segments=0)
            check(outer == expected and all(map(natural, outer.values())), 'finestra esterna')
        else:
            check(row['final'] == 'FINAL_STOPPED' and row['server_post_match'] is None
                  and outer is None, 'riclassificazione del turno escluso')
        result[key] = dict(qualified=accepted, server_after_verified=accepted,
                           service_restored=row['restored'], server_window=outer,
                           read=operation(row['read'], False), write=operation(row['write'], True))
    return result


def render(raw):
    return json.dumps(replay(json.loads(raw, object_pairs_hook=unique)),
                      indent=2, sort_keys=True, allow_nan=False) + '\n'


if __name__ == '__main__':
    print(render(Path(sys.argv[1]).read_bytes()), end='')
