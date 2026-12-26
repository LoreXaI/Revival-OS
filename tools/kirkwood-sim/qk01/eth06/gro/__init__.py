# SPDX-License-Identifier: GPL-3.0-or-later
"""IPv4 work at stack entry. Historical proxies never fill missing IP counters."""

ECN = ("InNoECTPkts", "InECT0Pkts", "InECT1Pkts", "InCEPkts")
ERRORS = ("InHdrErrors", "InAddrErrors", "InUnknownProtos", "InDiscards",
          "ReasmReqds", "InCsumErrors")
FIELDS = {"Ip": ("InReceives", *ERRORS[:-1]), "IpExt": (*ECN, ERRORS[-1])}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def snapshot(text):
    """Read paired headers by namespace, never by column position."""
    framed = any(line.startswith(("BEGIN ", "END ")) for line in text.splitlines())
    if framed:
        # Never accept a truncated acquisition as an unbracketed legacy pair.
        for group, family in zip(tables(text), ("Ip", "IpExt", "Ip")):
            require(sum(r["group"] == family for r in group["rows"]) == 1, family)
    out = {}
    for family, keys in FIELDS.items():
        rows = [line.split()[1:] for line in text.splitlines()
                if line.startswith(family + ":")]
        if family == "Ip" and len(rows) == 4:
            # For physical campaigns bracket IpExt with two Ip samples.
            require(rows[0] == rows[2] and len(rows[3]) == len(rows[0]), family)
            for key in keys:
                if key not in rows[0] or len(rows[1]) != len(rows[0]):
                    raise ValueError(key)
                index = rows[0].index(key)
                require(rows[1][index] == rows[3][index], "traffic inside snapshot")
            rows = rows[:2]
        require(len(rows) == 2, family)
        head, values = rows
        require(len(head) == len(set(head)) == len(values), family)
        row = dict(zip(head, values))
        for key in keys:
            value = row.get(key, "")
            require(value.isascii() and value.isdecimal(), key)
            out[key] = int(value)
    return out


def ipv4(before, after):
    """Same boot, network namespace and drained edges verified by caller."""
    delta = {}
    for key in ("InReceives", *ECN, *ERRORS):
        a, b = before.get(key), after.get(key)
        require(type(a) is int and type(b) is int and 0 <= a <= b < 2**64, key)
        delta[key] = b - a
    require(not any(delta[k] for k in ERRORS), "IPv4 errors/discards/reassembly")
    segments = sum(delta[k] for k in ECN)
    skbs = delta["InReceives"]
    require(0 < skbs <= segments, "empty/incoherent edges")
    return dict(delta=delta, weighted_ipv4=segments, segments_per_ipv4_skb=segments/skbs)


def proxy(flows):
    """Only for overlapping RX on one host. processed is shared across ports."""
    require(len(flows) in (1, 2), "expected single or dual RX")
    require(len({x["pair_sha256"] for x in flows}) == len(flows), "duplicate flow")
    for x in flows:
        require(x["port"] in ("ge0", "ge1") and
                all(type(x[k]) is int for k in ("begin", "end", "data_segs_in")) and
                0 <= x["begin"] < x["end"] < 2**32 and x["data_segs_in"] > 0,
                "invalid softnet window")
    require(max(x["begin"] for x in flows) < min(x["end"] for x in flows),
            "no common processing interval")
    processed = max(x["end"] for x in flows) - min(x["begin"] for x in flows)
    data = sum(x["data_segs_in"] for x in flows)
    return dict(processed=processed, tcp_data_segments=data,
                data_per_processed=data/processed, segments_per_ipv4_skb=None)


def tables(text):
    """Retain ordered columns and raw decimal strings, including signed sentinels.

    Input is the complete output of edges.sh, separated from transport framing.
    No unrecognised records are silently dropped. Keep original input separately.
    """
    lines = text.splitlines()
    out = []
    for name in ("snmp", "netstat", "snmp"):
        require(lines and lines.pop(0) == "BEGIN " + name, "missing source")
        rows = []
        while lines and lines[0] != "END " + name:
            require(len(lines) >= 2, "short record")
            h, v = lines.pop(0).split(), lines.pop(0).split()
            require(h and v and h[0].endswith(":") and h[0] == v[0] and
                    1 < len(h) == len(v), "mismatched columns")
            require(all(x.isascii() and x.removeprefix("-").isdecimal()
                        for x in v[1:]), "invalid counter")
            rows.append(dict(group=h[0][:-1], columns=h[1:], values=v[1:]))
        require(rows and lines and lines.pop(0) == "END " + name, "missing end")
        out.append(dict(source=name, rows=rows))
    require(not lines, "trailing input")
    return out
