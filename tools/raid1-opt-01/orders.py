#!/usr/bin/env python3
"""Independent reduction of tick deltas and member counters, with a portable extract."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re

TAGS = ("REF", "BITMAP", "C4", "LDMIA", "LDMIA", "C4", "BITMAP", "REF")
MODES = ("check", "repair", "limited", "mixed")


def need(flag):
    if not flag:
        raise ValueError("unexpected guest record")


def collect(path):
    trials = []
    for pos, tag in enumerate(TAGS):
        d = path / f"{pos:02}-{tag}"
        log = (d/"console").read_bytes()
        digest = sha256(log).hexdigest()
        need(digest == json.loads((d/"end.json").read_text())["console"])
        lines = log.decode().splitlines()
        for marker in (f"IDENTITY {tag}", f"VERIFIED {tag} perf raid1 2 1.0", "FINISH rc=0"):
            need(lines.count(marker) == 1)
        keep = [line.split() for line in lines if re.match(r"^(BEGIN|EDGE|B |C |RESULT)\s",line)]
        reader = [line.split()[1:] for line in lines if line.startswith("READER ")]
        need(len(reader) == 1)
        trials.append({"reader_ns":reader[0], "tag":tag, "console_sha256":digest, "records":keep})
    return trials


def reduce(trials):
    need(tuple(t["tag"] for t in trials) == TAGS)
    rows = []
    for trial in trials:
        records = trial["records"]
        need(len(records)==32)
        row = dict(tag=trial["tag"])
        for j, mode in enumerate(MODES):
            block = records[j*8:(j+1)*8]
            need([x[0] for x in block]==["BEGIN","EDGE","B","C","EDGE","B","C","RESULT"])
            need(block[0][1] == ("check" if mode == "limited" else mode))
            sectors = int(block[0][2])
            need(sectors == 130944)
            start, end = block[1],block[4]
            need(start[2]==end[2]=="cpu" and len(start)==len(end)==13)
            ticks = [int(y)-int(x) for x,y in zip(start[3:],end[3:])]
            busy = sum(ticks[:3]+ticks[5:8])
            ns = int(block[-1][1])
            need(busy>0 and 0<ns<=int(end[1])-int(start[1]))
            member = []
            for begin, finish in zip(block[2:4],block[5:7]):
                need(len(begin)==len(finish)==18)
                delta = [int(y)-int(x) for x,y in zip(begin[1:],finish[1:])]
                member.append(dict(read_ops=delta[0],read_sectors=delta[2],write_sectors=delta[6]))
            need(sum(m["read_sectors"] for m in member) == 2*sectors+(16384 if mode=="mixed" else 0))
            row[mode] = dict(ticks=busy,ms_MiB=10*busy*2048/sectors,
                             rate_MiB_s=sectors*1e9/2048/ns, members=member)
        durations = [int(x) for x in trial["reader_ns"]]
        total, longest, overlap = map(int, records[-1][2:5])
        need(len(durations)==64 and min(durations)>0 and max(durations)==longest)
        need(sum(durations)==total and 0<overlap<=64)
        row["reader"] = dict(ms=total/1e6, p95_ms=sorted(durations)[60]/1e6,
                             max_ms=longest/1e6, overlap=overlap)
        rows.append(row)
    comparisons = []
    for index in (1,2,3,4,5,6):
        base = rows[0 if index<4 else 7]
        item = rows[index]
        deltas = {}
        for mode in MODES:
            r,v = base[mode], item[mode]
            deltas[mode] = dict(saved_pct=100*(1-v["ticks"]/r["ticks"]),
                                speed_pct=100*(v["rate_MiB_s"]/r["rate_MiB_s"]-1))
        deltas["reader"] = {key+"_pct":100*(item["reader"][key]/base["reader"][key]-1)
                            for key in ("ms","p95_ms","max_ms")}
        comparisons.append(dict(index=index,delta=deltas))
    return dict(observed=rows, compared=comparisons)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("input",type=Path)
    opt = cli.parse_args()
    traces = collect(opt.input) if opt.input.is_dir() else json.loads(opt.input.read_text())["traces"]
    print(json.dumps({"traces":traces,"result":reduce(traces)},sort_keys=True, separators=(",",":")))
