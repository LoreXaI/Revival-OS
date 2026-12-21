# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative association on a strictly internal pre-trigger interval.

One armed port and one uninterrupted relative flow. No live collection,
clock fitting or recovery inference. A caller has to verify the independent
anchor and both capture envelopes before attesting scope_sha256.
"""
import hashlib
import json
import re

if __package__:
    from . import decode, sync
else:
    import decode
    import sync

REQUIRED = ("independent_anchor", "single_armed_port", "same_end_to_end_flow",
            "serial_epoch_verified", "wire_frame_geometry_verified",
            "wire_contiguous", "retained_suffix_contiguous")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def scope_sha256(raw, meta, wire, exchanges, policy, origins, anchor_sha256):
    """Bind the attestation to one set of inputs. Not proof by itself."""
    fields = [sha(raw), meta, wire, exchanges, policy, origins, anchor_sha256]
    return sha(json.dumps(fields, allow_nan=False, sort_keys=True,
                          separators=(",", ":")).encode("ascii"))


def _window(x):
    sync.check(isinstance(x, list) and len(x) == 2 and
               all(map(sync.uint, x)) and x[0] < x[1], "window")
    return x


def _intersects(bounds, window):
    return bounds[0] <= window[1] and bounds[1] >= window[0]


def _strict(bounds, window):
    return window[0] < bounds[0] <= bounds[1] < window[1]


def _wire_event(event, origins, error):
    """The wire input has its own relative sequence space, already oriented."""
    sync.check(event["kind"] in ("rx","tx") and sync.uint(event["id"]), "wire direction")
    a,b = origins if event["kind"] == "tx" else origins[::-1]
    sync.check(sync.uint(event.get("error_ns",0)) and event.get("error_ns",0) <= error,
          "wire timestamp error exceeds bound")
    result = dict(event, error_ns=error)
    for k,offset in (("seq",a),("end",a),("ack",b)):
        sync.check(type(event[k]) is int, "wire sequence")
        sync.check(abs(event[k]-offset) < sync.HALF, "ambiguous serial epoch")
        result[k] = (event[k]-offset) % sync.MOD
    if event.get("sack") is not None:
        blocks = []
        for x,y in event["sack"]:
            sync.check(type(x) is int and type(y) is int and
                       max(abs(x-b),abs(y-b)) < sync.HALF, "wire SACK epoch")
            blocks.append([(x-b)%sync.MOD, (y-b)%sync.MOD])
        result["sack"] = blocks
    return result


def interior(raw, meta, wire, exchanges, policy, proof, *, decoder=decode):
    """Return pairs strictly inside the requested L interval or None.

    wire supplies projected data and reverse ACKs in relative external time
    and unwrapped relative sequence space. Both event errors are *upper*
    bounds for the whole trace. The policy includes finite path bounds.
    """
    try:
        return _verified(raw, meta, wire, exchanges, policy, proof, decoder=decoder)
    except (TypeError, KeyError, ValueError, IndexError, OverflowError):
        return None


def _verified(raw, meta, wire, exchanges, policy, proof, *, decoder=decode):
    check = sync.check
    check(all(type(x) is dict for x in (proof, policy, meta)), "object")
    check(all(proof[k] is True for k in REQUIRED), "independent evidence")
    origins = proof["origins"]
    check(isinstance(origins, list) and len(origins)==2 and
          all(type(x) is int for x in origins), "origins")
    witness = proof["anchor_sha256"]
    check(re.fullmatch("[a-f0-9]{64}", witness) and witness not in ("0"*64,sha(raw)),
          "anchor source")
    scope = scope_sha256(raw,meta,wire,exchanges,policy,origins,witness)
    check(scope == proof["scope_sha256"] and witness != scope, "scope")

    report = decoder.decode(raw, meta)
    edge = report["edges"]
    check(meta["circular"] and meta["trigger"] and
          edge["lost_before"] > 0 and not meta["unanchored"], "overwritten ring")
    check(edge["open_attempt"] is None and edge["return_without_attempt"] is None,
          "incomplete TCP request")
    events = report["events"]
    ends = [e for e in events if e["kind"] == "retransmit_return"]
    # One armed port, capacity greater than the entire tail. The first
    # trigger has to be retained and all consumed tail records accounted.
    check(ends and len(events)-1-ends[0]["id"] == 64-meta["tail_remaining"],
          "no certified trigger")
    local_error = policy["local_error_ns"]
    wire_error = policy["wire_error_ns"]
    receiver = policy["receiver"]
    check(all(map(sync.uint, (local_error,wire_error))) and type(receiver) is bool,
          "timestamp errors")
    paths = (policy["tx_path_ns"],policy["ack_path_ns"])
    for p in paths:
        check(isinstance(p,list) and len(p)==2 and all(map(sync.uint,p)) and p[0]<=p[1],
              "finite path bounds")
    radius = max(p[1] for p in paths)
    core = _window(policy["focus_ns"])
    padding = [core[0]-radius,core[1]+radius]
    outer = _window(policy["wire_span_ns"])
    clock = sync.Clock(exchanges,policy["drift_ppm"],policy["sync_error_ns"])
    begin,end = (clock.to_local(t,wire_error) for t in outer)
    check(begin and end, "calibration does not bracket the wire interval")
    domain = [max(events[0]["ns"]+local_error, begin[1]),
              min(events[-1]["ns"]-local_error, ends[0]["ns"]-local_error, end[0])]
    check(_strict(padding,domain), "insufficient bilateral coverage")

    def subset(rows, external):
        kept, target = [], set()
        for row in rows:
            if row["kind"] == "retrans":
                continue
            t = row["ns"]
            bounds = clock.to_local(t,wire_error) if external else [t-local_error,t+local_error]
            check(bounds is not None, "outside calibration")
            if not _intersects(bounds,padding):
                continue
            if _intersects(bounds,core):
                check(_strict(bounds,core), "uncertain membership")
                target.add(row["id"])
            kept.append(row)
        check(target, "empty core")
        return kept,target

    projection = decoder.export(report,receiver=receiver,error_ns=local_error)
    for i in projection["omitted_ids"]:
        t = events[i]["ns"]
        check(not _intersects([t-local_error,t+local_error],padding), "other traffic")
    check(not projection["local_complete"], "expected incomplete full capture")
    check(isinstance(wire,list) and all(type(e) is dict and sync.uint(e["ns"]) and
          outer[0] <= e["ns"] <= outer[1] for e in wire), "wire envelope")
    converted = [_wire_event(e,origins,wire_error) for e in wire]
    sync._events(converted,True,receiver)
    left,lids = subset(projection["local"],False)
    for r in left:
        if r["kind"] == "rx":
            begin_id = events[r["id"]]["begin_id"]
            check(begin_id is not None and begin_id != edge["open_poll"], "incomplete poll")
    right,rids = subset(converted,True)
    # Both windows extend beyond the core. All possible competitors for
    # a core-to-core pair must be included on BOTH sides of the graph.
    paired = sync.associate(exchanges,left,right,drift_ppm=clock.ppm,
                            sync_error_ns=policy["sync_error_ns"],tx_path_ns=paths[0],
                            ack_path_ns=paths[1],receiver=receiver,common_basis=True,
                            local_complete=True,wire_complete=True)
    check(not paired["reasons"] and not paired["unresolved_directions"], "projection")
    pairs = [p for p in paired["driver"] if p["id"] in lids]
    check(pairs and all(p["status"]=="unique" for p in pairs) and
          {p["wire_id"] for p in pairs} == rids and len(pairs)==len(rids),
          "ambiguous, missing or crossing the core")
    return dict(schema="eth06-f25-inner-v1", scope_sha256=scope, anchor_sha256=witness,
                focus_ns=core, support_ns=padding, guaranteed_pretrigger_ns=domain,
                lost_before=edge["lost_before"], trigger_id=ends[0]["id"],
                full_capture_complete=False, fit_allowed=False, recovery_cause=None,
                candidates_examined=dict(local=len(left), wire=len(right)), pairs=pairs)
