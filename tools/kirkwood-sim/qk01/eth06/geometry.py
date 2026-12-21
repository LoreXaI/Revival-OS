# SPDX-License-Identifier: GPL-3.0-or-later
"""Predictions for the conditional GE0 RX experiment. No network access.

Do not infer packet sizes from a byte total alone. TCP may merge writes,
change segmentation, and recover data before or after a burst boundary.
"""
import json
from .analysis import MIB, checked, require

KIB = 1024
BASE = 64*KIB
SHAPES = {"32": (32*KIB, 1), "64": (BASE, 1), "128": (128*KIB, 1),
          "pair32": (32*KIB, 2)}


def hypothesis(block, mss):
    require(checked(block) and checked(mss), 'positive geometry')
    full, tail = divmod(block, mss)
    return dict(full=full, last_B=tail or mss, partial=bool(tail),
                segments=full+int(bool(tail)))


def predict(shape, rate=4, mib=32, mss=1448):
    size, writes = SHAPES[shape]
    burst = size*writes
    require(checked(rate) and checked(mib) and mib*MIB % burst == 0, 'workload')
    period, remainder = divmod(10**9*burst, rate*MIB)
    require(not remainder, 'fractional period')
    return dict(shape=shape, write_B=size, writes_per_release=writes, release_B=burst,
                releases=mib*MIB//burst, period_ns=period, rate_MiB_s=rate,
                payload_MiB=mib, mss_B=mss, per_write=hypothesis(size, mss),
                per_release=hypothesis(burst, mss))


def evidence(plan, tx):
    """Report signed discrepancies, never a causal label. Use local TCP_INFO."""
    d = tx['delta']
    n, size = checked(d['total_retrans']), checked(d['bytes_retrans'])
    mss = plan['mss_B']
    require(d['bytes_acked'] == plan['payload_MiB']*MIB, 'coverage')
    require(len(tx['ends']) == 2 and all(s['snd_mss']==mss for s in tx['ends']), 'MSS changed')
    out = {}
    for key, times in (('per_write',plan['writes_per_release']), ('per_release',1)):
        geom = plan[key]
        expected = geom['segments']*plan['releases']*times
        segs = checked(d['data_segs_out'])
        out[key] = dict(expected_original_segments=expected,
                        original_segment_residual=None if None in (n,segs) else segs-n-expected,
                        tail_byte_residual=None if not n or size is None else size-n*geom['last_B'])
    return dict(out, retrans=n, retrans_B=size, dsack_dups=d['dsack_dups'],
                total_rto=d['total_rto'], host_probes=tx['host_global']['TCPLossProbes'],
                fit_allowed=False)


def profile():
    return dict(schema="eth06-burst-v1", fit_allowed=False, protocol="TCP IPv4",
                direction="PC to GE0", design="conditional on native paced screen",
                cases=[predict(s, rate, mib) for rate,mib in ((4,32),(8,64)) for s in SHAPES],
                limitations=["same MSS at endpoints does not establish MSS within a window",
                             "same byte mean can result from different packet sizes",
                             "host-wide probes are not per-socket evidence",
                             "a single application write may need multiple system calls",
                             "data_segs_out minus retrans is an accounting check"])


if __name__ == '__main__':
    print(json.dumps(profile(),sort_keys=True,indent=2))
