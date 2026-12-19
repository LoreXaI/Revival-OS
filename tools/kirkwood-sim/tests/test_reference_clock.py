# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent, tick-by-tick oracle for the event-driven CPU calendar."""
from collections import Counter
from dataclasses import dataclass
from random import Random
import unittest

from core.clock import Clock, Slice


PRIORITY = ("irq", "napi", "deferred", "task")


@dataclass
class Work:
    name: str
    ready: int
    context: str
    duration: int
    prefix: int
    spent: int = 0


def reference(jobs, horizon):
    totals = Counter()
    blocked = 0
    done = []
    active = None
    # Ties at a given arrival time follow list order. Re-select at every tick.
    waiting = sorted(jobs, key=lambda x: (PRIORITY.index(x.context), x.ready))
    for tick in range(horizon + 1):
        while active is None or active.spent >= active.prefix:
            active = next((job for job in waiting if job.ready <= tick), None)
            if active is None or active.duration:
                break
            done.append((active.name, active.ready, tick, 0))
            waiting.remove(active)
            active = None
        if tick == horizon:
            break
        if active is None:
            totals["idle"] += 1
            continue
        totals[active.context] += 1
        blocked += int(active.spent < active.prefix)
        active.spent += 1
        if active.spent == active.duration:
            done.append((active.name, active.ready, tick + 1, active.duration))
            waiting.remove(active)
            active = None
    return totals, blocked, done


class ClockReference(unittest.TestCase):
    def test_calendar_against_ticks(self):
        for seed in range(500):
            with self.subTest(seed=seed):
                rng = Random(seed)
                cpu = Clock(cpu_first=bool(seed % 2))
                jobs = []

                def submit(job):
                    cpu.submit(job.name, job.context,
                               lambda: Slice(job.duration, job.prefix, lambda: None))

                for i in range(35):
                    arrival = rng.randrange(75)
                    context = rng.choice(PRIORITY)
                    duration = rng.randrange(8)
                    prefix = duration if context == "irq" else rng.randrange(duration + 1)
                    job = Work(str(i), arrival, context, duration, prefix)
                    jobs.append(job)
                    cpu.at(arrival, "new", lambda j=job: submit(j))

                cpu.run(90)
                expected = reference(jobs, 90)
                self.assertEqual((cpu.totals, cpu.blocked, cpu.jobs), expected)
