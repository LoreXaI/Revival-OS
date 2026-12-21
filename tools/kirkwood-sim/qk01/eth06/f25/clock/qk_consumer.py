# SPDX-License-Identifier: GPL-3.0-or-later
"""Relative, in-memory consumer of a single eth06.sequence.analyse connection."""
if __package__:
    from .sync import associate, check, MOD, uint
else:
    from sync import associate, check, MOD, uint


def consume(report, local, sync, *, local_side, origins, end_to_end, error_ns,
            receiver=False, **clock_and_coverage):
    """Use only the admitted data direction and reverse pure ACKs.

    origins = [local0, external0] of the independently verified first ACK
    in driver order, expressed in the sequence report basis. Reverse on RX.
    Wire times use the sequence report's relative ns, as must sync exchanges.
    Missing attribution never becomes a zero-latency training example.
    """
    check(type(end_to_end) is bool and type(local_side) is int and local_side in (0,1)
          and type(receiver) is bool and uint(error_ns), "consumer parameters")
    result = dict(fit_allowed=False, delay_bounds_ns=None, association=None)
    if not end_to_end:
        return dict(result, reason="unverified_flow_or_proxy")
    if origins is None or sync is None:
        return dict(result, reason="unknown_basis_or_clock")
    check(report["schema"]=="eth06-sequence-v1" and len(report["connections"])==1,
          "expected one relative TCP flow")
    directions = report["connections"][0]["directions"]
    check([d["side"] for d in directions]==[0,1] and len(origins)==2, "directions")
    wire = []
    for side, direction in enumerate(directions):
        if direction["origin"] != "syn" or None in origins:
            return dict(result, reason="unknown_origin")
        seq0, ack0 = origins if side == local_side else origins[::-1]
        check(type(seq0) is int and type(ack0) is int, "relative origins")
        data = (side == local_side) != receiver
        for e in direction["events"]:
            # The input is already cropped externally to a common transfer.
            if e["flags"] & 7 or not e["flags"] & 16:
                continue
            if bool(e["payload_B"]) != data:
                continue
            check(e["end"]-e["seq"]==e["payload_B"], "sequence length")
            sack = e.get("sack")
            wire.append(dict(ns=e["ns"], error_ns=error_ns,
                             kind="tx" if side==local_side else "rx",
                             seq=(e["seq"]-seq0)%MOD, end=(e["end"]-seq0)%MOD,
                             ack=(e["ack"]-ack0)%MOD,
                             sack=None if sack is None else [[(x-ack0)%MOD,(y-ack0)%MOD] for x,y in sack]))
    wire.sort(key=lambda e:e["ns"])
    for i,e in enumerate(wire):
        e["id"]=i
    evidence = associate(sync, local, wire, common_basis=True, receiver=receiver,
                         **clock_and_coverage)
    result["association"]=evidence
    parts=evidence["driver"]
    if parts and not evidence["wire_unassigned"] and all(p["status"]=="unique" for p in parts):
        result["delay_bounds_ns"]=[p["delay_ns"] for p in parts]
        return dict(result, reason=None)
    return dict(result, reason="incomplete_or_ambiguous")
