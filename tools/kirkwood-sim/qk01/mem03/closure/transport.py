"""Reconcile the published C2/C0 TCP endpoints, without joining unrelated sockets."""
from collections import defaultdict
from .stock import require


def normalise(rows):
    by_protocol = defaultdict(list)
    unique = set()
    for r in rows:
        key = tuple(r[k] for k in ("session_id", "run_id", "window_id", "protocol", "flow_id"))
        require(key not in unique and r["continuous"] and r["last_ns"] > r["first_ns"], "flow identity")
        unique.add(key)
        d = r["delta"]
        require(all(r["after"][k]-r["before"][k] == v >= 0 for k, v in d.items()), "counter drift")
        by_protocol[r["protocol"]].append(d)
    require(set(by_protocol) == {"smb", "nfs"}, "missing protocol")
    out = {}
    for proto, samples in by_protocol.items():
        total = {k: sum(d[k] for d in samples) for k in ("total_retrans", "bytes_acked", "bytes_retrans")}
        require(total["bytes_acked"] > 0, "missing ACK")
        out[proto] = dict(total, n=len(samples), positive=sum(d["total_retrans"] > 0 for d in samples),
                          per_ack_MiB=total["total_retrans"]*1048576/total["bytes_acked"])
    return out


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(normalise([json.loads(line) for line in sys.stdin]), indent=2))
