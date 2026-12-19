"""Counterexample using synthetic arrival times at the B4 average rate."""
import json
from pathlib import Path


def batch(times, count, timeout):
    """Assume a timer starting on the first event and an OR count threshold."""
    pending = []
    waits = []
    interrupts = 0
    for t in times:
        if pending and t >= pending[0] + timeout:
            waits.extend(pending[0] + timeout - p for p in pending)
            interrupts += 1
            pending.clear()
        pending.append(t)
        if len(pending) == count:
            waits.extend(t - p for p in pending)
            interrupts += 1
            pending.clear()
    if pending:
        waits.extend(pending[0] + timeout - p for p in pending)
        interrupts += 1
    assert len(waits) == len(times) and min(waits) >= 0 and max(waits) <= timeout
    return interrupts, sum(waits) / len(waits), max(waits)


def main():
    rows = json.loads(Path(__file__).with_name('r4-deltas.json').read_text())
    row, = [r for r in rows if (r['variant'], r['window']) == ('B', 4)]
    n = sum(row[f'm{i}_{k}'] for k in ('reads', 'writes') for i in range(2))
    duration = int(row['elapsed_s'] * 1_000_000)
    assert n == 7072 and duration == 31_250_000
    for burst in (1, 2, 4):
        times = [(i//burst)*burst*duration//n + 10*(i % burst) for i in range(n)]
        assert times == sorted(times) and times[-1] + 100 < duration
        assert batch(times, 1, 100) == (n, 0, 0)
        irq, mean, worst = batch(times, 4, 100)
        print(f'group={burst}  irq={irq}  mean_us={mean:.1f}  max_us={worst}')


if __name__ == '__main__':
    main()
