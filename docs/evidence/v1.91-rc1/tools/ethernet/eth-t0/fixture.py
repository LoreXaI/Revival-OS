"""Generate an ETH-T0 decoder test input. Numbers are invented, including ns."""
from pathlib import Path

# id, budget, tx, rx, refill_ok, failed, link, reason, accepted,
# [relative_ns, raw MAIN, masked MAIN, relative EXT ns, raw EXT]
CASES = (
    (1, 64, 5, 2, 2, 0, 0, "write", 1, [(230, 6, 6, 270, 1), (870, 0, 0, 0, 0)]),
    (2, 64, 0, 0, 0, 0, 0, "write", 0, [(130, 1, 0, 0, 0)]),
    (3,  0, 0, 0, 0, 0, 0, "zero", 0, []),
    (4, 64, 64, 0, 0, 0, 0, "tx", 0, []),
    (5, 64, 0, 50, 64, 0, 0, "refill", 0, []),
    (6, 64, 0, 64, 63, 1, 0, "budget", 0, []),
    (7, 64, 64, 1, 64, 0, 0, "both", 0, [(110, 4, 4, 0, 0)]),
    (8, 64, 1, 2, 1, 1, 0, "write", 1, [(400, 0, 0, 0, 0)]),
)


def generate():
    yield "synthetic 1 8 8 0 0"
    for i, budget, tx, rx, ok, failed, link, reason, accepted, causes in CASES:
        start = 10_000 * i
        issued = reason == "write"
        row = [i, budget, tx, rx, ok, failed, link, reason, accepted,
               start, start + 900 if issued else 0, start + 980 if issued else 0,
               start + 1050 if issued else 0, start + 1100, 50, len(causes)]
        for main_at, raw, masked, ext_at, ext in causes:
            row.extend([start + main_at, raw, masked, start + ext_at if ext_at else 0, ext])
        yield " ".join(map(str, row))


if __name__ == "__main__":
    Path(__file__).with_name("synthetic.txt").write_text("".join(line + "\n" for line in generate()))
