"""Loss-aware empirical distributions for a single frozen T0 capture."""
from collections import Counter, defaultdict


def band(n):
    return "0" if not n else "1-16" if n <= 16 else "17-63" if n < 64 else "64+"


def summarize(rows):
    if not rows:
        raise ValueError("empty capture, no timing distribution")
    meta = rows[0]
    groups = defaultdict(list)
    for r in rows:
        key = (band(r["tx_desc"]), band(r["rx_desc"]), band(r["refill"]),
               r["failed"], bool(r["links"]), r["complete_done"], r["no_rearm"])
        groups[key].append(r)
    result = []
    for (tx, rx, refill, fail, link, accepted, reason), group in groups.items():
        result.append(dict(tx_desc=tx, rx_desc=rx, refill=refill, failed=fail,
                           link=link, complete_done=accepted, no_rearm=reason, n=len(group),
                           entry_to_rearm_ns=sorted(r["entry_to_rearm_ns"] for r in group if not reason),
                           last_read_to_rearm_ns=sorted(r["last_read_to_rearm_ns"] for r in group if not reason)))
    return dict(source_kind=meta["source_kind"], clock=meta["clock"], stride=meta["stride"],
                seen=meta["seen"], saved=len(rows), lost=meta["lost_polls"],
                skipped=meta["seen"] - len(rows) - meta["lost_polls"],
                omitted_reads=sum(r["omitted_reads"] for r in rows),
                clock_pair_delta_ns=sorted(r["clock_pair_delta_ns"] for r in rows),
                no_rearm=Counter(r["no_rearm"] for r in rows if r["no_rearm"]), groups=result)
