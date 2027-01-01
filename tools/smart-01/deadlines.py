"""Steady cold SMART long test, no host IO. Count solicitations, not time saved."""
import json


def replay(role, phase, period, variant, missing=None):
    if role not in (0,1) or variant not in ('ref','A','AB'):
        raise ValueError('scenario')
    # Both start with an actual, valid full reading at second zero. A may
    # export an observation only at the next monitor poll. Acknowledged job.
    horizon = 6 * period
    thermal = 0
    poll = 0
    full = 0
    health, scheduler, reuse = [], [], []
    missing_seconds = peak_age = 0
    for now in range(1, horizon+1):
        # If both clocks coincide, the maintenance writer completes first.
        if now % period == 0 and now != missing:
            scheduler.append(now)
            if variant != 'ref':
                if full and now-full < 15:
                    reuse.append(now)
                poll = now
        if (now-phase) % 30 == 0:
            if variant == 'AB' and now-poll <= 375 and now-max(full,poll) >= 210:
                full = now
                health.append(now)
            thermal = max(full,poll)
        age = now-thermal
        peak_age = max(peak_age,age)
        missing_seconds += age > 300
    return dict(polls=len(scheduler), refreshes=len(health), age_max_s=peak_age,
                stale_s=missing_seconds, running_under_15s=len(reuse),
                acquisition_cdb=5*len(scheduler)+7*len(health))


def matrix():
    cases = {}
    for period, missing in ((300,None),(320,None),(300,600)):
        for mode in ('ref','A','AB'):
            results = [replay(0,i,period,mode,missing) for i in range(30)]
            if results != [replay(1,i,period,mode,missing) for i in range(30)]:
                raise ValueError('role dependence')
            stats = {k:[min(r[k] for r in results),max(r[k] for r in results)] for k in results[0]}
            stats['stale_phases_per_role'] = sum(r['stale_s']>0 for r in results)
            cases[f'{mode}-{period}-miss{missing or 0}'] = stats
    if cases['AB-300-miss0']['stale_s'] != [0,0] or cases['A-300-miss0']['stale_phases_per_role'] != 28:
        raise ValueError('discriminant')
    if cases['AB-300-miss600']['stale_s'][0] <= 0:
        raise ValueError('missing poll should defeat continuity')
    return dict(cases=cases, trials=2*30*len(cases), periods=6,
                limits='Synthetic seconds, 30 phases, two roles, poll first, no service delay. CDB exclude independent passive probes and start/finish.')

if __name__ == '__main__':
    print(json.dumps(matrix(), sort_keys=True, indent=2))
