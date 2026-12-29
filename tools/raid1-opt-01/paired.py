#!/usr/bin/env python3
"""Check both orders from the serial archives. Align the first interval at reader readiness."""
import argparse
import base64
import gzip
from hashlib import sha256
import json
from pathlib import Path

from mixed import need


def check(root, name):
    source = (root / name).read_bytes()
    boots = json.loads(source)["boots"]
    expected = (["REF", "C4", "LDMIA"] if name == "main.json" else ["REF", "C4"])
    need([b["tag"] for b in boots] == expected + expected[::-1], "order")
    rows = []
    for n, b in enumerate(boots):
        raw = (root / b["mode"] / f'{n % len(expected):02}-{b["tag"]}' / "console").read_bytes()
        digest = sha256(raw).hexdigest()
        need(digest == b["receipts"]["console"], "console")
        segment = raw.split(b"RECORD-BEGIN")[1].split(b"RECORD-END")[0]
        wave = gzip.decompress(base64.b64decode(segment)).decode().split("RUN ")[1:]
        meta = [x.split()[1:] for x in raw.decode().splitlines() if x.startswith("PHASE ")]
        need(len(meta) == 12 and raw.count(b"FINISH rc=0") == 1, "boot")
        for i, (data, phase, reported) in enumerate(zip(wave, meta, b["rows"], strict=True), 1):
            idx, policy, cap, probe, delay, path, depth = phase
            fields = [line.split() for line in data.splitlines()]
            need(int(idx) == i and fields[0] == [policy, probe, delay, path, "130944"], "phase")
            need([int(cap), int(depth)] == [reported["limit_KiB_s"], reported["depth"]], "profile")
            need([x[0] for x in fields[1:72]] == ["EDGE","B","C"]*2+["END"]+["SL"]*64, "rows")
            cpu = [int(y)-int(x) for x,y in zip(fields[1][3:], fields[4][3:], strict=True)]
            busy = sum(cpu[:8])-cpu[3]-cpu[4]
            sectors = sum(int(fields[j+3][3])-int(fields[j][3]) for j in (2,3))
            need(sectors == (261888 if policy != "off" else 0) +
                 (16384 if path == "/tmp/data/payload" else 0), "dose")
            startup, last, done = map(int, fields[7][1:4])
            sl = fields[8:72]
            need([int(x[1]) for x in sl] == list(range(64)), "slice index")
            ends = [startup] + [int(x[7]) for x in sl]
            aligned = [y-x for x,y in zip(ends, ends[1:])]
            raw_ns = [int(x[2]) for x in sl]
            first_includes_start = not (int(probe) or int(delay))
            need(0 < min(aligned) and ends[-1] == last <= done, "clock")
            need(raw_ns == [aligned[0]+startup*first_includes_start] + aligned[1:], "intervals")
            need(busy == reported["busy"] and done/1e6 == reported["wall_ms"] and
                 sum(raw_ns)/1e6 == reported["reader_ms"] and
                 sorted(raw_ns)[60]/1e6 == reported["p95_ms"], "published result")
            rows.append(dict(module=b["tag"], order=b["mode"], source=digest, policy=policy,
                             cap=int(cap), depth=int(depth), probe=int(probe), delay_us=int(delay),
                             path=path, cpu=cpu, sectors=sectors, startup_ns=startup, done_ns=done,
                             intervals_ns=aligned))
    return dict(sha256=sha256(source).hexdigest(), rows=rows)


def metrics(row):
    x = row["intervals_ns"]
    cpu = row["cpu"]
    need(len(x) == 64 and min(x) > 0 and min(cpu) >= 0 and row["sectors"] == 278272, "profile")
    raw = x.copy()
    if not row["probe"]:
        raw[0] += row["startup_ns"]
    return dict(busy=sum(cpu[:3]+cpu[5:8]), aligned_p95=sorted(x)[60],
                prior_p95=sorted(raw)[60], reader=sum(x), wall=row["done_ns"])


def compare(a, b):
    ref, var = metrics(a), metrics(b)
    delta = {k: round(100*(var[k]/ref[k]-1), 3) for k in ref}
    rate = ref["wall"]/var["wall"]
    delta.update(raid_rate=round(100*(rate-1),3), matched=abs(rate-1)<=.05)
    return delta


def review(data):
    main, grid = (data[k]["rows"] for k in ("main.json", "grid.json"))
    need((len(main), len(grid)) == (72, 48), "coverage")
    for row in main + grid:
        x = row["intervals_ns"]
        need(len(x) == 64 and min(x) > 0 and row["startup_ns"] >= 0 and
             sum(x) + row["startup_ns"] <= row["done_ns"], "interval bounds")
        need(row["sectors"] == (261888 if row["policy"] != "off" else 0)
             + (16384 if row["path"] == "/tmp/data/payload" else 0), "sectors")
        if row["policy"] != "off":
            expected = "native" if row["cap"] in (200000, 16384) else "carry"
            need(row["policy"] == expected, "regulator")
    for mode in ("ascending", "descending"):
        for tag in ("REF", "C4"):
            group = {(x["depth"],x["policy"],x["probe"]) for x in grid
                     if x["order"] == mode and x["module"] == tag}
            need(group == {(d,p,q) for d in (1,2,4,8)
                           for p,q in (("native",0),("native",1),("carry",1))}, "thresholds")
    pairs = []
    for order in ("forward","reverse"):
        for probe in (0,1):
            cells = {(x["module"], x["cap"]): x for x in main if x["order"] == order
                     and x["probe"] == probe and x["path"] == "/tmp/data/payload"
                     and not x["delay_us"] and x["policy"] != "off"}
            need(len(cells)==12, "matrix")
            for tag in ("C4","LDMIA"):
                for cap in (200000,16384,19968,79872):
                    a, b = cells["REF",cap], cells[tag,cap]
                    pairs.append(dict(order=order, probe=probe, tag=tag, cap=cap,
                                      delta_pct=compare(a,b)))
    return pairs


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("source", type=Path)
    p = cli.parse_args().source
    data = ({k:check(p,k) for k in ("main.json","grid.json")} if p.is_dir()
            else json.loads(p.read_bytes())["data"])
    print(json.dumps(dict(data=data, pairs=review(data)), indent=2, sort_keys=True))
