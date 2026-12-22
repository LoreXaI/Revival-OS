# SPDX-License-Identifier: GPL-3.0-or-later
"""Deterministic phase sweep of web supervision. No clock, network or service I/O."""
import json
from dataclasses import asdict, dataclass
from math import ceil

AUTO = 2000
MANAGED = 1000
OUTER = 15000
STOP_WAIT = 5000
REARM = 2000
ARM = 4000
TRIAL = {"listener": 60000, "tls": 180000}
TICK = 10
WINDOW = 300000
WORK = (0, 250, 600)  # synthetic, not TCG or NAS execution times
NOTICE = 50  # synthetic delivery + dispatch, only if the matching event exists


@dataclass(frozen=True)
class Strategy:
    name: str
    child_stop: int
    lan_label: int
    policy_tls: int
    notify: bool = False
    readiness: bool = False

    def delays(self):
        return (self.child_stop, self.lan_label, self.policy_tls)


# Only the stable, already listening auto loop is varied. An event wakes a
# full recheck; it never replaces authoritative reads or mutates a deadline.
STRATEGIES = (
    Strategy("auto-b9", AUTO, AUTO, AUTO),
    Strategy("full-1", 1000, 1000, 1000),
    Strategy("full-5", 5000, 5000, 5000),
    Strategy("full-15", 15000, 15000, 15000),
    Strategy("split-2-2-15", 2000, 2000, 15000, notify=True),
    Strategy("event-2", AUTO, AUTO, AUTO, notify=True),
    Strategy("event-2-listen", AUTO, AUTO, AUTO, notify=True, readiness=True),
)


def phase(period, fault, notice=None):
    """Integer ms. At a tie, sample already taken, fault belongs to next lap."""
    if period <= 0 or fault < 0 or (notice is not None and notice < 0):
        raise ValueError("invalid duration")
    lag = period - fault % period
    return lag if notice is None else min(lag, notice)


def stats(values):
    values = sorted(values)
    n = len(values)
    return dict(n=n, min=values[0], median=(values[(n-1)//2]+values[n//2])/2,
                p95=values[ceil(n*.95)-1], max=values[-1])


def sweep(sleep, work, notice=None):
    """Start-to-start = sleep + work. One snapshot per group at its sample.
    Latency to sampling excludes all downstream work. Groups are marginal,
    not synchronized processes. Only persistent faults have guaranteed hits.
    """
    if sleep <= 0 or work < 0 or (sleep+work) % TICK:
        raise ValueError("duration off phase grid")
    period = sleep + work
    delays = [phase(period, t, notice) for t in range(0, period, TICK)]
    return dict(period_ms=period, latency_ms=stats(delays),
                samples_per_300s=[WINDOW//period, ceil(WINDOW/period)],
                transient_250ms_missed=sum(d >= 250 for d in delays),
                stop_no_slack_before_cleanup=sum(d >= STOP_WAIT for d in delays))


def trial(sleep, work, lifetime, notice=None):
    """From effective activation (arm already elapsed), on the old listener.

    Assume expiration remains enforced at the next authoritative sample. A
    file event at staging cannot serve as a timer at activation or expiry.
    Lifetime left is an optimistic upper bound when the outer loop restarts:
    detach, readiness, scheduling and confirmation have nonnegative costs.
    """
    period = sleep + work
    delays = [phase(period, t+ARM, notice) for t in range(0, period, TICK)]
    return dict(first_retry_ms=stats([d+REARM for d in delays]),
                window_left_at_retry_ms=stats([max(0, lifetime-d-REARM) for d in delays]),
                no_time_left=sum(d+REARM >= lifetime for d in delays))


def strategy(s, work):
    fields = ("child_stop", "lan_label", "policy_tls")
    fallback = {k: sweep(t, work) for k, t in zip(fields, s.delays())}
    for k in ("lan_label", "policy_tls"):
        del fallback[k]["stop_no_slack_before_cleanup"]
    return dict(
        profile=asdict(s), synthetic_work_ms=work,
        periods_within_incumbent_sleep=all(t <= AUTO for t in s.delays()),
        no_event_or_lost=fallback,
        if_event_delivered={k: sweep(t, work, NOTICE)["latency_ms"]
                            for k, t in zip(fields, s.delays())} if s.notify else None,
        child_exit_first_outer_attempt_ms=stats(
            [phase(s.child_stop+work, t)+REARM for t in range(0,s.child_stop+work,TICK)]),
        # No successful HTTP transaction is implied even in this extension.
        steady_listen_loss_ms=(fallback["child_stop"]["latency_ms"] if s.readiness else None),
        steady_https_stall_ms=None, broker_exit_ms=None,
        trial={tag: trial(s.policy_tls, work, duration) for tag, duration in TRIAL.items()},
        # A correctly armed timer using /proc/uptime can trigger revalidation.
        # Expiration may cause detachment only after selection actually changes.
        trial_if_timer_fires={tag: trial(s.policy_tls, work, duration, NOTICE)
                              for tag, duration in TRIAL.items()} if s.notify else None,
    )


def recovery_claim(*, armed=True, normal=True, locked=False, consumed=0):
    """S55 action recover, assuming it obtained manage.lock. Before start.
    No liveness guarantee from a claim. Even a failed start consumes one.
    """
    if type(consumed) is not int or not 0 <= consumed <= 3:
        raise ValueError("bad recovery count")
    if not normal or not armed or locked:
        return "skip", consumed
    return ("exhausted", consumed) if consumed == 3 else ("claim", consumed+1)


def report():
    return dict(schema="web-recovery-v1", source="ab2001cca92182ee5bfafc0fa1681532178173c1",
                origin="synthetic-phases", device_measured=False, fit_allowed=False,
                phase_step_ms=TICK, horizon_ms=WINDOW, event_if_available_ms=NOTICE,
                s55_stop_sleep_budget_ms=STOP_WAIT, arm_ms=ARM, lifetime_ms=TRIAL,
                auto_startup=dict(samples=11, sleep_ms=AUTO, retry_sleep_ms=REARM,
                                  identity_retry_ms=5000, missing_state_or_bind_ms=2000),
                managed_startup=dict(samples=41, sleep_ms=MANAGED,
                                     max_address_wait_sleeps=90),
                launcher_loss_unlocked={str(w): sweep(OUTER, w)["latency_ms"] for w in WORK},
                managed_child_loss={str(w): sweep(MANAGED, w)["latency_ms"] for w in WORK},
                claim_budget=3, auto_variants=[strategy(s, w) for s in STRATEGIES for w in WORK])


if __name__ == "__main__":
    print(json.dumps(report(), sort_keys=True, indent=2))
