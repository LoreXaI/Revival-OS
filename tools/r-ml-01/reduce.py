"""Reconstruct complete ARM926 cells. Raw times in ns, summaries in ms."""
from hashlib import sha256
import json
from pathlib import Path
import re

from context import bucket
from learn import rules


_HERE = Path(__file__).resolve().parent
_DOSE = 130944  # sectors per member, 1023 x 64 KiB
_MIB = 1 << 20
_NAMES = "MAP EDGE B C MIX GATES JOB STATES YIELDS".split()


def _check(ok, what):
    if not ok:
        raise ValueError(what)


def _digest(data):
    return sha256(data).hexdigest()


def acquire(path: Path, phases=None, distance=False):
    """Check sealed inputs and guest completion before extracting raw records."""
    raw = {name: (path / name).read_bytes() for name in ("start.json", "console")}
    end = json.loads((path / "end.json").read_bytes())
    _check(end == {k: _digest(v) for k, v in raw.items()}, "receipt")
    start = json.loads(raw["start.json"])
    tag, order, kit = start["tag"], start["mode"], start["kit"]
    _check(tag in ("REF", "C4") and order in ("start", "return")
           and start["case"] == ["raid1", 2, "1.0"], "profile")
    pins = {k: h for h, k in (x.split() for x in (_HERE / ("distance.sha256" if distance else "ml.sha256")).read_text().splitlines())}
    _check(start["boot"]["kernel"] == pins["arch/arm/boot/zImage"]
           and kit["raid1.ko"] == pins[tag+".ko"] and kit["note"] == pins[tag+".note"]
           and kit["phases.sh"] == _digest(phases or (_HERE / "phases.sh").read_bytes()), "kit pins")
    lines = [x.strip() for x in raw["console"].decode().splitlines() if x.strip()]
    for marker in ("NEGATIVE-ABI", "NEGATIVE-SHA", "IDENTITY "+tag,
                   f"VERIFIED {tag} {order} raid1 2 1.0", "FINISH rc=0",
                   "Pass 5: Checking group summary information"):
        _check(lines.count(marker) == 1, marker)
    for item in kit:
        _check(item+": OK" in lines, "kit "+item)
    _check(lines.count("payload: OK") == 4 and any("[2/2] [UU]" in x for x in lines),
           "payload or degraded")
    size, = (int(x.split()[1]) for x in lines if x.startswith("SIZE "))
    cells = []
    seq = []
    for line in lines:
        name, _, data = line.partition(" ")
        if name == "CELL":
            _check(not seq, "incomplete cell")
            params = list(map(int, data.split()))
            _check(len(params) == 4 and (tag == "C4" or not params[-1]), "CELL")
            cells.append(dict(params=params, **{key: [] for key in _NAMES}))
            jobs = ["JOB"] * (1 if params[0] == 1 else 2)
            seq = ["MAP"]*4 + ["EDGE", "B", "C"]*2 + ["MIX", "GATES"] + jobs + ["STATES", "YIELDS"]
        elif name in _NAMES:
            _check(seq and seq.pop(0) == name, "record order "+name)
            if name == "EDGE":
                _check(" cpu " in data, "EDGE cpu")
                data = data.replace(" cpu ", " ", 1)
            if name == "STATES":
                _check(not data or re.fullmatch(r"[0-9]+(,[0-9]+)*", data), "STATES")
                data = data.replace(",", " ")
            cells[-1][name].append(list(map(int, data.split())))
    _check(cells and not seq, "incomplete plan")
    plan = "".join(" ".join(map(str, c["params"]))+"\n" for c in cells)
    _check(_digest(plan.encode()) == kit["plan"], "plan digest")
    for cell in cells:
        reduce_cell(size, cell, distance)
    return dict(name=path.name, size=size, start=start, sha256=end, cells=cells)


def _mapping(size, maps, r, w):
    _check(len(maps) == 4 and abs(r-w) >= 8, "overlapping targets")
    for i, (actor, pos, dest, lo, hi, flags) in enumerate(maps):
        # Before the initial fill, fallocate may leave an unwritten extent.
        allowed = 1 | (0 if i % 2 else 2048)  # LAST, UNWRITTEN
        _check(actor == i//2 and dest == (r, w)[actor]*_MIB
               and lo <= dest and dest+8*_MIB <= hi <= size*512
               and not (flags & ~allowed) and not ((lo | hi | pos) % 4096)
               and pos == maps[actor*2][1], "FIEMAP")
    _check(abs(maps[1][1]-maps[3][1]) >= 8*_MIB, "overlapping offsets")


def _barriers(size, g, k, r, w):
    _check(len(g) == 30, "GATES length")
    for off in (0, 8, 16):
        n, slow, ns, lo, hi, first, last, active = g[off:off+8]
        _check(slow <= n and active <= n and (not slow) == (not ns), "gate counts")
        if not n:
            _check(not any(g[off:off+8]), "empty gate")
            continue
        _check(lo <= hi < size, "sector range")
        indexes = {bucket(x << 17) for x in range(lo >> 17, (hi >> 17)+1)}
        _check(first in indexes and last in indexes, "sector index")
        if off and g[5] not in indexes:
            _check(not active, "impossible active index")
    _check(g[0] == _DOSE//128 and g[3:5] == [size-_DOSE, size-128], "MD range")
    _check(max(g[24:28]) <= g[1] <= sum(g[24:28]) and max(g[28:]) <= g[17] <= sum(g[28:]),
           "gate reasons")
    _check(not (g[26] or g[29] or g[9]), "freeze")
    streams = [r, w] if k == 2 else [r]
    _check(g[8] == 64*len(streams) and g[11] == min(streams)*2048
           and g[12] == max(streams)*2048+63*256, "read ranges")
    if k >= 3:
        # Journal and metadata may have a different index to the payload.
        _check(g[16] and g[19] <= w*2048 and g[20] >= w*2048, "write range")


def reduce_cell(size, c, distance=False):
    """Validate a cell, retaining member deltas and actual yield positions."""
    k, r, w, m = c["params"]
    _check(k in (1, 2, 3, 5, 6, 7) and ((distance and m in (30,31)) or m in rules() or (size==393088 and m in (4127061501,0x44444444))), "kind/mask")
    _check((size+128) % 2048 == 0 and _DOSE <= size <= 1 << 32, "size")
    _check(all(type(v) is int and v >= 0 for key in ["params"] + _NAMES
               for row in ([c[key]] if key == "params" else c[key]) for v in row), "counter")
    _mapping(size, c["MAP"], r, w)
    (g,), (mix,), (states,), ([count],) = (c[key] for key in ("GATES", "MIX", "STATES", "YIELDS"))
    if distance:
        _check(len(g)==32,"extra gates")
    _barriers(size, g[:30] if distance else g, k, r, w)

    def delta(key, width):
        x, y = c[key]
        _check(len(x) == len(y) == width, "width "+key)
        if key == "EDGE":
            _check(0 < x[0] < y[0], "edge clock")
        else:
            _check(x[8] == y[8] == 0, "residual I/O "+key)
        d = [b-a for a, b in zip(x, y)]
        _check(min(d) >= 0, "delta "+key)
        return d

    cpu = delta("EDGE", 11)
    ticks = sum(cpu[1:4]+cpu[6:9])
    _check(len(mix) == 2 and mix[0] == k and 0 < mix[1] <= cpu[0] and ticks, "MIX")
    member = [delta(key, 17) for key in ("B", "C")]
    _check(min(d[2] for d in member) >= _DOSE
           and sum(d[2] for d in member) == 2*_DOSE+16384*(1+(k == 2)), "read dose")
    _check(k < 3 or min(d[6] for d in member) >= 16384, "replication")
    latency = []
    _check(len(c["JOB"]) == 1+(k != 1), "job count")
    for j, (actor, overlap, end, *times) in enumerate(c["JOB"]):
        _check(actor == j and overlap == 64 and len(times) == 64 and min(times) > 0
               and sum(times) <= end <= mix[1], "JOB overlap/duration")
        latency.append(dict(p95=sorted(times)[60]/1e6, max=max(times)/1e6, ms=end/1e6))
    positions = [x >> 5 for x in states]
    _check(len(states) < 512 and all(0 < x <= _DOSE//128 for x in positions)
           and all(a < b for a, b in zip(positions, positions[1:])), "state log")
    slots = [x >> 5 for x in states if (m >> (x & 31)) & 1]
    if distance and m in (30,31):
        slots=[]
        for x in states:
            block=x>>5
            if (x&7)==1:
                continue
            if m==30 and (not slots or block-slots[-1]>4):
                slots.append(block)
            if m==31 and block+1<_DOSE//128:
                slots.append(block+1)
    _check(len(slots) == count, "yield count")
    return dict(case=f"{(size+128)//2048}-{k}-{r}-{w}", mask=m,
                app_ms=max(a["ms"] for a in latency), total_ms=mix[1]/1e6, ticks=ticks,
                p95=latency[0]["p95"], max=latency[0]["max"], actors=latency,
                positions=slots, drains=len(states), gates=g, member=member)
