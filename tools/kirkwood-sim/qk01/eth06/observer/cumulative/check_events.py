"""Reconstruct the only two allowed ARM926 guest event sequences."""
import hashlib
import json
from pathlib import Path
import sys


def check(rows):
    if set(rows) != {'positive', 'loss'}:
        raise ValueError('cases')
    mib = 1 << 20
    h = hashlib.sha256()
    for _ in range(49):
        h.update(bytes(mib))
    expected = []
    for i in range(1, 6):
        expected.append(f'B {i}')
        expected.extend(f'P {i} {x*mib}' for x in (8, 16, 24, 32, 40, 48, 49))
        expected.append(f'OK {i}')
    expected.append('END')
    for key, row in rows.items():
        good = key == 'positive'
        frames = expected if good else expected[:11]
        sha = hashlib.sha256(('\n'.join(frames)+'\n').encode()).hexdigest()
        required = dict(goal=5, confirmed=5 if good else 1,
                        confirmed_B=(5 if good else 1)*49*mib,
                        partial_sink_B=0 if good else 8*mib,
                        outcome='complete' if good else 'channel_eof',
                        client_complete=good, hardware_provider=None,
                        physical=False, fit_allowed=False, frames=frames,
                        frame_sha256=sha, file_sha256=h.hexdigest())
        if any(type(row[k]) is not type(v) or row[k] != v for k, v in required.items()):
            raise ValueError('invalid session or loss boundary')
        cleanup = {'guest_staging_removed', 'independent', 'password_removed',
                   'ports_closed', 'processes_absent', 'samba_stopped'}
        if set(row['recovery']) != cleanup or any(v is not True for v in row['recovery'].values()):
            raise ValueError('recovery')
        if not 0 < row['guest_guard_cpu_ns'] <= row['guest_guard_active_ns'] <= 65_000_000_000:
            raise ValueError('guest time')


if __name__ == '__main__':
    check(json.loads(Path(sys.argv[1]).read_bytes()))
    print('PASS 46 complete frames, 11 before channel loss, 2 recoveries')
