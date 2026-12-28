"""Discrete service chains on SIM-05's integer, preemptive calendar."""
from collections import Counter
from core.clock import Clock, Slice


class Engine:
    """One core. Atomic IRQ, preemptible NAPI, task quanta and autonomous FIFOs."""
    def __init__(self, quantum_us=2000):
        if type(quantum_us) is not int or quantum_us < 1:
            raise ValueError('quantum')
        self.clock = Clock()
        self.quantum = quantum_us
        self.free = Counter()
        self.device = Counter()
        self.wait = Counter()
        self.cpu_done = Counter()

    @property
    def now(self):
        return self.clock.now // 1000

    def later(self, delay, name, callback):
        if type(delay) is not int or delay < 0:
            raise ValueError(name)
        self.clock.at(self.clock.now + delay * 1000, name, callback)

    def launch(self, name, chain, done):
        """A chain yields (kind, microseconds). Only resources with equal names serialize."""
        def step():
            for kind, us in chain:
                if type(us) is not int or us < 0:
                    raise ValueError((kind, us))
                if not us:
                    continue
                if kind in ('task', 'irq', 'napi', 'deferred'):
                    self._cpu(name, kind, us, step)
                elif kind == 'delay':
                    self.wait[name, kind] += us
                    self.later(us, name, step)
                else:
                    queued = max(0, self.free[kind] - self.now)
                    self.free[kind] = self.now + queued + us
                    self.wait[name, kind] += queued
                    self.device[name, kind] += us
                    self.later(queued + us, name, step)
                return
            done()
        step()

    def _cpu(self, name, kind, us, done):
        part = min(self.quantum, us) if kind == 'task' else us
        ready = self.now

        def finish():
            self.cpu_done[name, kind] += part
            self.wait[name, kind] += self.now - ready - part
            if us == part:
                done()
            else:
                self._cpu(name, kind, us - part, done)
        self.clock.submit(name, kind, lambda: Slice(part * 1000, part * 1000 if kind == 'irq' else 0, finish))

    def run(self, horizon_us=120_000_000):
        self.clock.run(horizon_us * 1000, limit=3_000_000)
        if self.clock.stopped != 'sink':
            raise RuntimeError(self.clock.stopped or 'no sink by horizon')
        cpu = self.cpu_done.copy()
        job = self.clock.current
        if job:
            cpu[job.name, job.context] += job.used // 1000
        for _, _, queued in self.clock.ready:
            cpu[queued.name, queued.context] += queued.used // 1000
        if sum(cpu.values()) + self.clock.totals['idle']//1000 != self.now:
            raise RuntimeError('lost service time')
        return cpu

    def stop(self):
        self.clock.stopped = 'sink'
