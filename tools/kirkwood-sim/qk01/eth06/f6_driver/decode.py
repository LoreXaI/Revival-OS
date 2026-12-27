# SPDX-License-Identifier: GPL-3.0-or-later
"""F6 witness + ETH-T0 v4 page zero and ARM32 LE binary together."""
from hashlib import sha256
import re
from struct import pack_into

from ..f25.sim.decoder import poll_decode as v4


def capture(page: str, payload: bytes, witness: str, ifindex: int, mode: str,
            capacity=256, circular=False):
    """Preserve v4 as-is. A denied completion has no write iff bit 2 is on."""
    v4.check(type(ifindex) is int and 0 < ifindex < 2**31 and
             re.fullmatch('[01]{3}', mode), 'expected interface/mode')
    v4.check(re.fullmatch(r'f6-v1(?: (?:0|[1-9][0-9]{0,19})){6}\n', witness), 'witness')
    values = list(map(int, witness.split()[1:]))
    idx, bits, calls, ok, tx, suppressed = values
    v4.check(idx == ifindex and bits == int(mode, 2) and max(values) < 2**64,
             'F6 selection')
    header, preview = v4.header(page)
    poll = header['poll']
    v4.check(header['t0-h3-v4'][1] == idx and
             suppressed == (poll[4] if bits & 4 else 0), 'F6 rearm')
    v4.check(ok <= poll[7] and 0 <= calls-ok <= poll[8] and
             (bits & 2 or not calls), 'F6 RX')
    v4.check(tx <= header['ie'][3] and (bits & 1 or not tx), 'F6 TX')
    saved = header['t0-h3-v4'][4]
    stride = v4.RECORD.size
    v4.check(len(payload) == saved*stride and len(preview) == min(saved, 2),
             'F6 stream length')
    # The historic v4 validator checks request <= result <= write <= tail.
    # For suppressed writes only, validate request <= result <= tail with a
    # temporary duplicate of result as the upper endpoint of a zero interval.
    # Require the actual zero sentinel in both source views first. Never
    # export that temporary endpoint as a measured write or hash that view.
    stream = bytearray(payload)
    lines = page.splitlines()
    omitted = []
    for pos in range(saved):
        fields = v4.RECORD.unpack_from(payload, pos * stride)
        result, write = fields[3:5]
        accepted, reason = fields[14:16]
        if reason != v4.REASONS.index('write'):
            continue
        skip = not accepted and bits & 4
        v4.check(result and (write == 0) == bool(skip), 'F6 write sentinel')
        if skip:
            omitted.append(pos)
            pack_into('<Q', stream, pos*stride+32, result)
            if pos < 2:
                values = preview[pos].split(' ')
                v4.check(len(values) >= 21 and values[12] == '0', 'F6 text sentinel')
                values[12] = str(result)
                lines[9+pos] = ' '.join(values)
    v4.check(len(omitted) <= suppressed, 'F6 skipped writes')
    original = v4.capture('\n'.join(lines)+'\n' if omitted else page, stream,
                          capacity, circular)
    for pos in omitted:
        original['polls'][pos].update(rearm_ns=None, reason='suppressed')
    original.update(schema='eth06-f6-poll-v1', mode=mode,
                    page_sha256=sha256(page.encode('ascii')).hexdigest(),
                    stream_sha256=sha256(payload).hexdigest(),
                    witness_sha256=sha256(witness.encode('ascii')).hexdigest(),
                    f6=dict(r1_calls=calls, r1_map_ok=ok, tx_napi_calls=tx,
                            suppressed=suppressed))
    return original
