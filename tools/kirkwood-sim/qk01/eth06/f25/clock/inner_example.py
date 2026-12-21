# SPDX-License-Identifier: GPL-3.0-or-later
"""Fabricated chronology. No capture, addresses or payloads."""
import json
if __package__:
    from . import inner
else:
    import inner


def seal(d):
    p = d["proof"]
    p["scope_sha256"] = inner.scope_sha256(d["raw"], d["meta"], d["wire"],
                                               d["exchanges"], d["policy"], p["origins"], p["anchor_sha256"])
    return d


def case(*, competitor=False, segments=1):
    meta = dict(port=0, capacity=4096, seen=4403, saved=4096, lost=307,
                unanchored=0, errors=0, circular=True, trigger=True, tail_remaining=61)
    n = 4096-11
    # In the overwritten prefix, one ACK anchor and 306 interrupts.
    rows = []
    poll, irq = 0, 306
    def add(t, kind, seq=0, ack=0, size=0, bits=0, count=0):
        nonlocal poll, irq
        poll += kind == 2
        irq += kind == 1
        rows.append(inner.decode.ROW.pack(t,poll,irq,seq,ack,size,kind<<24|bits<<16|count))
    for i in range(n):
        add(500+i,1)
    add(4980,5,0 if competitor else 3000,0,1448,16,1)
    add(5000,5,0,0,1448,16,segments)
    add(5200,2,size=64)
    add(5300,4,0,1448,0,16,1)
    add(5350,3,size=1)
    add(5900,6,0,0,1448,3,1)
    add(5950,5,0,0,1448,16,1)
    add(6000,7,0,0,1448,3,1)
    for t in (6100,6200,6300):
        add(t,1)
    # The first neighboring TX has no observed peer. A dropped segment
    # is possible even with contiguous observer coverage at both points.
    wire = [dict(id=11, ns=4920, kind="tx", seq=71, end=1519, ack=91),
            dict(id=12, ns=5180, kind="rx", seq=91, end=91, ack=1519)]
    policy = dict(receiver=False, drift_ppm=0, sync_error_ns=0,
                  local_error_ns=1, wire_error_ns=1, wire_span_ns=[200,9000],
                  tx_path_ns=[0,80], ack_path_ns=[0,80], focus_ns=[4990,5500])
    proof = dict.fromkeys(inner.REQUIRED, True)
    proof.update(origins=[71,91], anchor_sha256=inner.sha(b"SYNTHETIC L0=71 E0=91"))
    return seal(dict(raw=b"".join(rows), meta=meta, wire=wire, policy=policy,
                     exchanges=[[0,110,110,20],[10000,10110,10110,10020]], proof=proof))


def example():
    missing = case()
    missing["proof"]["independent_anchor"] = False
    return dict(source_kind="synthetic", inner=inner.interior(**case()),
                adjacent_competitor=inner.interior(**case(competitor=True)),
                unknown_anchor=inner.interior(**missing), fit_allowed=False)


if __name__ == "__main__":
    print(json.dumps(example(),indent=2,sort_keys=True))
