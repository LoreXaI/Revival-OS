#!/usr/bin/env python3
"""Read one frozen 18-row histogram. The score counts ARM words, never CPU time."""
import json
from pathlib import Path
import sys


def score(text):
    rows = [list(map(int, row.split())) for row in text.splitlines()]
    if len(rows) != 18:
        raise ValueError("expected bins 0..17")
    total = attempts = covered = covered_attempts = saved = 0
    for i, row in enumerate(rows):
        n, calls, opened, full, fallback, alloc, dma, tries, napi = row
        failed = alloc + dma
        if n != i or min(row) < 0 or max(row) >= 2**64:
            raise ValueError(row)
        if opened > calls or failed + full > calls or napi > full or fallback > tries:
            raise ValueError(row)
        minimum = calls * n + failed
        if tries < minimum or (i < 17 and tries != minimum) or (not calls and tries):
            raise ValueError(row)
        if napi and (not n or n > 16 or napi * n > tries - fallback):
            raise ValueError(row)
        total += calls
        attempts += tries
        covered += napi
        covered_attempts += n * napi
        saved += (7*n - 13) * napi
    return dict(calls=total, attempts=attempts, full_napi_calls=covered,
                full_napi_attempts=covered_attempts, open_calls=sum(r[2] for r in rows),
                empty_calls=rows[0][1], fallback_attempts=sum(r[4] for r in rows),
                alloc_failures=sum(r[5] for r in rows), map_failures=sum(r[6] for r in rows),
                selected_path_arm_words_saved=saved if covered else None)


if __name__ == "__main__":
    print(json.dumps(score(Path(sys.argv[1]).read_text()), indent=2))
