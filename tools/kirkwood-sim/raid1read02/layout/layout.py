"""Finite mapping of aligned KiB intervals. No I/O dispatch or timing."""
import argparse
import hashlib
import json
from dataclasses import dataclass
from math import lcm
from pathlib import Path

SHA = "05852f9e35457df9d6c29bac04dee30354554855eeb902db4c4f6838309b13cf"
EVIDENCE = Path("wiki/docs/testing/evidence/raid1-read-01/v1/regression.json")
WINDOWS = (128, 256, 512, 1024, 2048, 4096, 8192)
RPC = 256
SIZE = 128 * 1024  # KiB per synthetic member, excluding metadata


@dataclass(frozen=True)
class Layout:
    level: str
    n: int
    chunk: int = 512

    def __post_init__(self):
        valid = {"single": (1,), "linear": (2, 3, 4), "raid1": (2, 3, 4),
                 "raid0": (2, 3, 4), "raid5": (3, 4), "raid6": (4,),
                 "raid10": (4,), "f2": (4,), "o2": (4,)}
        if self.n not in valid.get(self.level, ()):
            raise ValueError("unsupported geometry")
        if self.chunk not in (64, 128, 256, 512, 1024):
            raise ValueError("unsupported chunk in KiB")

    @property
    def parity(self):
        return {"raid5": 1, "raid6": 2}.get(self.level, 0)

    @property
    def width(self):
        return {"single": 1, "raid1": 1, "raid10": 2, "f2": 2, "o2": 2}.get(
            self.level, self.n - self.parity)

    @property
    def striped(self):
        return self.level not in ("single", "linear", "raid1")

    def limits(self, member_opt=0, previous=128):
        """Conditional values after queue limits commit. No user cap."""
        c = self.chunk if self.striped else 0
        opt = c * (self.n if self.level in ("f2", "o2") else self.width)
        if member_opt:
            opt = lcm(member_opt, opt) if opt else member_opt
        ceiling = c if self.level == "raid0" else 1024 if self.parity else 32767
        maximum = min(ceiling, max(1280, opt))
        ra = max(previous, 128, 2 * opt)
        return {"chunk": c or None, "io_min": max(4, c), "io_opt": opt,
                "ra_commit": ra, "ra_sequential": 2 * ra,
                "max_request": maximum, "io_pages": maximum // 4}

    def placement(self, x):
        """Return ((eligible member, local KiB), ...), parity members, run KiB."""
        if not 0 <= x < SIZE * self.width:
            raise ValueError("outside data volume")
        n, c, mode = self.n, self.chunk, self.level
        if mode == "linear":
            d, off = divmod(x, SIZE)
            return ((d, off),), (), SIZE - off
        if mode in ("single", "raid1"):
            run = SIZE - x if mode == "single" else 65536 - x % 65536
            return tuple((d, x) for d in range(n)), (), run
        k, off = divmod(x, c)
        run = c - off
        if mode == "raid10":
            row, d = divmod(2 * k, n)
            return ((d, row * c + off), (d + 1, row * c + off)), (), run
        if mode in ("f2", "o2"):
            row, d = divmod(k, n)
            loc = row * c * (2 if mode == "o2" else 1) + off
            stride = c if mode == "o2" else SIZE // 2
            return ((d, loc), ((d + 1) % n, loc + stride)), (), run
        row, col = divmod(k, self.width)
        p = n - 1 - row % n
        parity = tuple((p + j) % n for j in range(self.parity))
        d = (p + self.parity + col) % n if parity else col
        return ((d, row * c + off),), parity, run

    def pieces(self, start, size, quantum=RPC):
        """Partition into hypothetical BIOs no larger than quantum and mapping runs."""
        if start < 0 or size <= 0 or quantum <= 0:
            raise ValueError("invalid interval")
        if (start + size) > self.width * SIZE:
            raise ValueError("read outside data volume")
        x = start
        while x < start + size:
            copies, _, run = self.placement(x)
            length = min(run, size - (x - start), quantum - (x - start) % quantum)
            yield x, length, copies
            x += length

    def horizon(self, size, start=0, quantum=RPC):
        return summarize(list(self.pieces(start, size, quantum)))


def summarize(spans):
    """Matching ignores sizes. Bound the unavoidable load on the busiest device too."""
    owners = [[d for d, _ in copies] for _, _, copies in spans]
    sizes = [length for _, length, _ in spans]
    masks = [sum(1 << d for d in row) for row in owners]
    bound = max(sizes)
    for subset in range(1, 1 << (1 + max(map(max, owners)))):
        forced = sum(size for size, mask in zip(sizes, masks) if not mask & ~subset)
        n = bin(subset).count("1")
        bound = max(bound, (forced + n - 1) // n)
    return [len(spans), len({row[0] for row in owners}), matching(owners), bound]


def matching(owners):
    """Maximum distinct members when each piece is read once."""
    partner = {}

    def add(i, seen):
        for d in owners[i]:
            if d in seen:
                continue
            seen.add(d)
            if d not in partner or add(partner[d], seen):
                partner[d] = i
                return True
        return False

    for i in range(len(owners)):
        add(i, set())
    return len(partner)


def rr_share(start, size, quantum, region):
    """READ-01 RR-LBA control, all restrictions satisfied, no extra split."""
    result = [0, 0]
    for x, length, _ in Layout("raid1", 2).pieces(start, size, quantum):
        result[x // region % 2] += length
    return result


def checked(path, expected):
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("input digest mismatch: " + path.name)
    return raw


def compatibility(evidence, archive=None):
    raw = json.loads(checked(evidence, SHA))
    out = []
    for i, record in enumerate(raw["compat"]):
        level, n, meta = record["case"]
        g = Layout(level, n)
        if record["abort"] or record["bad_dsa"] or record["mode"] != "compat":
            raise ValueError("case excluded")
        if archive:
            console = checked(archive / f"compat-{i:02}" / "console",
                              record["pins"]["console"]).lower()
            needle = {"raid0": b"512k chunks", "raid10": b"512k chunks 2 near-copies",
                      "raid5": b"level 5, 512k chunk, algorithm 2",
                      "raid6": b"level 6, 512k chunk, algorithm 2"}.get(level)
            if needle and not any(b"blocks super 1.2" in line and needle in line
                                  for line in console.splitlines()):
                raise ValueError("unexpected archive geometry")
        out.append({"case": record["case"], "decisions": record.get("decisions"),
                    "console_chunk_KiB": g.chunk if g.striped else None})
    if len(out) != 12:
        raise ValueError("incomplete compatibility matrix")
    return out


def run(evidence, archive=None):
    cases = compatibility(evidence, archive)
    layout = {}
    groups = {(row["case"][0], row["case"][1]) for row in cases}
    for level, n in sorted(groups | {("linear", 2), ("f2", 4), ("o2", 4)}):
        g = Layout(level, n)
        boundary = {"linear": SIZE, "raid1": 65536, "single": None}.get(level, g.chunk)
        layout[f"{level}-{n}"] = {
            "limits_KiB_except_io_pages": g.limits(),
            "aligned": [g.horizon(w) for w in WINDOWS],
            "cross_N256": g.horizon(RPC, boundary - 4) if boundary else None,
        }
    return {
        "source": {"commit": "c48b8be3833044170469a6a97f72a5aece0d8b64",
                   "file": str(EVIDENCE), "sha256": SHA},
        "compat_guest": cases,
        "model": {
            "units": "KiB", "member_size": SIZE, "quantum": RPC, "windows": WINDOWS,
            "columns": ["pieces", "first_copy_members", "distinct_members_upper", "busiest_min_KiB"],
            "layouts": layout,
            "fragmented_raid0_4": summarize([
                p for i in range(8) for p in Layout("raid0", 4).pieces(i * 2048, RPC)
            ]),
            "single_opt128": Layout("single", 1).limits(member_opt=128),
            "raid10_n2_chunk64": Layout("raid10", 4, 64).limits(),
            "rr_lba_KiB_by_member": {
                f"x{start}-w{size}-bio{bio}-region{region}": rr_share(start, size, bio, region)
                for start, size, bio, region in (
                    (0, 8192, 256, 128), (128, 8192, 256, 128), (0, 8192, 64, 128),
                    (0, 1024, 256, 4096), (3584, 1024, 256, 4096), (0, 8192, 256, 4096))
            },
        },
    }


if __name__ == "__main__":
    cmd = argparse.ArgumentParser(description=__doc__)
    cmd.add_argument("--evidence", type=Path, default=Path(__file__).resolve().parents[4] / EVIDENCE)
    cmd.add_argument("--archive", type=Path, help="optional original compat/ directory")
    args = cmd.parse_args()
    print(json.dumps(run(args.evidence, args.archive), sort_keys=True, separators=(",", ":")))
