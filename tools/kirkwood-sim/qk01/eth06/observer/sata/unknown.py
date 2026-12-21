# SPDX-License-Identifier: GPL-3.0-or-later
"""H3 sample_disk decision replay. No device I/O, fitting or production policy.

The observed path uses power cache transitions and counter deltas. Unseen
inputs to SMART decisions are varied separately. Time is integer uptime in s.
Source lines refer to buildroot/full-system/revival-storage-health at SOURCE.
"""
import argparse
from dataclasses import dataclass, replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

SOURCE = "e7fc907e0dbbcfcca27256e5a6f19b7016e2a3ad"
VARIANT_SHA = "56e0b907ef78abe43fe423ff81bdde8f52282ba5fd9435b199b4d094ca255675"
PINS = {
    "snapshots.json": "088f4c6ff2ba68e17a1ff1bc87db866c53afc26f973c0c581323394466c41639",
    "wake-result.json": "d69a235f4c3c3f08eda9bb1382d6ace6083923514560e6f768da6d44dd6c44d5",
}
S, U, P, H = "standby", "unknown", "spinning", "host-suspended"


def require(ok, label):
    if not ok:
        raise ValueError(label)


@dataclass(frozen=True)
class Drive:
    # Each role owns its own cache. Identity is (role, diskseq, failure_key).
    identity: tuple
    stats: tuple  # read, write, discard, flush, in-flight
    power: str
    probe_at: int | None
    last_activity: int | None = None
    power_probes: int = 0
    wakes: int = 0
    wake_cause: str | None = None
    # Extra memory in the counterfactual only. A cache hit never renews it.
    standby_at: int | None = None
    attempts: int = 0
    binding: tuple | None = None

    def key(self):
        # Role is implicit in the filename of the shell implementation.
        return (self.identity,self.probe_at,self.power_probes,self.wakes,self.attempts)


def observe(prev, now, answer, stats, *, identity=None, remember=False, memory_ok=True):
    """L443–500. 'answer' is the attempted power reply if a probe is due."""
    identity = prev.identity if identity is None else identity
    require(len(identity)==3 and type(identity[0]) is int and 0<=identity[0]<=1
            and type(identity[1]) is int and identity[1]>0 and identity[2] and type(now) is int and now>=0, "identity or time")
    require(answer in (S,U,P,H) and len(stats)==5 and
            all(type(x) is int and x>=0 for x in stats), "power or counters")
    stats = tuple(stats)
    reset = identity != prev.identity
    if reset:
        prev = Drive(identity, stats, U, None)
    require(prev.probe_at is None or prev.probe_at<=now, "clock regression")
    natural = prev.stats[:2] != stats[:2]
    reuse = (answer!=H and prev.probe_at is not None and now-prev.probe_at<15
             and not natural and prev.power!=H)
    probed = answer!=H and not reuse
    power = prev.power if reuse else answer
    direct = prev.power==S and power==P
    anchor = None
    if remember and prev.power==S:
        anchor = prev.probe_at
    if remember and prev.power==U and prev.binding==prev.key():
        anchor = prev.standby_at
    if power==H or (anchor is not None and
            not (prev.probe_at is not None and 0<=anchor<=prev.probe_at<10**10 and now-anchor<=75)):
        anchor = None
    bridged = (identity[0]<2 and prev.power==U and power==P and probed and anchor is not None)
    if power==S and probed and remember:
        anchor = now
    elif power!=U and not reuse:
        anchor = None  # consume before the SMART command can return unknown
    wake = direct or bridged
    current = Drive(identity,stats,power,now if probed else prev.probe_at,
                    now if natural else prev.last_activity,prev.power_probes+int(probed),
                    prev.wakes+int(wake),
                    ("block-io" if natural else "unknown") if wake else prev.wake_cause,
                    anchor,prev.attempts)
    if remember and memory_ok and power==U:
        current = replace(current,binding=current.key())
    return current, dict(natural_io=natural, probed=probed, cache_hit=reuse,
                         reset=reset, resumed=direct, bridged=bridged)


def decision(state, flags, now, *, action="thermal", stamp=None, last_attempt=None,
             raid_io_at=None, smart_minutes=30, timer_attempted=False, hot=False,
             timeout=False, failed=False, maintenance=False, native_until=None):
    """L511–590. Native timer deadline is supplied, never extended here.

    Assumes success of setup/identity checks. The output is a request to
    attempt acquisition, not an assertion that the device returned data.
    """
    role = state.identity[0]
    require(role in (0,1) and action in ("thermal","sample","start"),"caller")
    require(all(t is None or (type(t) is int and 0<=t<=now)
                for t in (stamp,last_attempt,raid_io_at)), "future clock")
    retry = 21600 if last_attempt is None else now-last_attempt
    elapsed = now-(stamp or 0)
    thermal = action=="thermal"
    due = 210 if thermal else smart_minutes*60
    recovery = flags["bridged"]
    resumed = flags["resumed"] or (recovery and not maintenance)
    peer = thermal and raid_io_at is not None and now-raid_io_at<=75
    active = flags["natural_io"] or peer
    member_wake = resumed and state.power==P
    # In the variant the recovered transition counts even in maintenance,
    # but it authorizes no extra SMART attempt while reserved.
    fresh = False
    if state.power!=P:
        reason = "standby" if state.power==S else "power-unknown"
    elif timer_attempted:
        reason = "timer-update"
    elif (hot or timeout) and retry>=30 and (elapsed>=30 or stamp is None):
        fresh,reason = True,"urgent"
    elif failed and retry>=210:
        fresh,reason = True,"smart-failure"
    elif member_wake and retry>=30:
        fresh,reason = True,"member-wake"
    elif maintenance and (not thermal or not active):
        reason = "maintenance"
    elif stamp is None and retry>=210:
        fresh,reason = True,"missing"
    elif active and (elapsed>=due or resumed) and retry>=30:
        fresh,reason = True,"io-due-or-resumed"
    elif elapsed>=due:
        if native_until is not None:
            fresh = thermal and now>=native_until
        else:
            fresh = (thermal or elapsed>=21600) and retry>=210
        reason = "safety" if fresh else "quiet"
    else:
        reason = "not-due"
    return dict(member_wake=member_wake,bridged=recovery,thermal_io=active,raid_handoff=peer,
                due_s=due,retry_s=retry,attempt=fresh,reason=reason)


def outcome(state, decision, now, stamp, result="success"):
    """L590–697, restricted to counter deltas and protection attribute."""
    require(result in ("success","unavailable",S,U),"SMART outcome")
    attempt = decision["attempt"]
    acquired = attempt and result=="success"
    power = result if attempt and result in (S,U) else state.power
    stamp = now if acquired else stamp
    attr = stamp if power==P and not (attempt and result=="unavailable") else None
    return dict(attempts_delta=int(attempt),acquisitions_delta=int(acquired),
                power=power,cache_stamp=stamp,protection_attr=attr,
                within_300s=attr is not None and 0<=now-attr<=300)


def commit(state, outcome_row):
    """After an attempted SMART read, unknown must not replay a detected wake."""
    if not outcome_row["attempts_delta"]:
        return state
    power = outcome_row["power"]
    current = replace(state,power=power,attempts=state.attempts+1,binding=None,
                      standby_at=state.probe_at if power==S else None)
    if power==U:
        current = replace(current,binding=current.key())  # remembers spinning
    return current


def replay(snapshots, wake):
    """Use only the first consistent publication per probe time, by role."""
    require(snapshots["same_identity"] and not snapshots["forced_refresh"]
            and wake["no_md_activity_observed"] and wake["fit_allowed"] is False,
            "observation scope")
    by_role = []
    require(len(wake["members"])==2,"missing member")
    for role,ref in enumerate(wake["members"]):
        chain = []
        prev = old = None
        for row in snapshots["snapshots"][2*role:]:
            m = row["members"][role]
            now = m["probe_at"]
            if now!=row["publication_s"] or (prev and now==prev.probe_at):
                continue
            require(m["power"]==m["input_power"] and not row["differences"],"mixed state")
            if prev is None:
                require(m["power"]==S,"standby required")
                prev = Drive((role,1,"v1"),tuple(m["stats"]),S,now,m["last_activity"],
                             m["power_probes"],m["wakes"],m["wake_cause"],attempts=m["attempts"])
                old = m
                continue
            drive,flags = observe(prev,now,m["power"],m["stats"])
            require(flags["probed"] and all(getattr(drive,k)==m[k] for k in
                    ("power","power_probes","last_activity","wakes","wake_cause")), "counter mismatch")
            attempts = m["attempts"]-old["attempts"]
            acquisitions = m["acquisitions"]-old["acquisitions"]
            require(0<=acquisitions<=attempts<=1 and
                    (drive.power!=U or attempts==0), "ambiguous power reply")
            chain.append(dict(label=row["label"],time_s=now,power=drive.power,
                              natural_io=flags["natural_io"],resumed=flags["resumed"],
                              delta_reads=drive.stats[0]-prev.stats[0],
                              delta_wakes=drive.wakes-prev.wakes,delta_probes=drive.power_probes-prev.power_probes,
                              delta_attempts=attempts,delta_acquisitions=acquisitions,
                              protection_attr=m["attr_at"]))
            if drive.power==P:
                break
            prev, old = drive, m
        require(bool(chain) and chain[-1]["power"]==P,"missing spinning response")
        first = ref["first_spin"]
        require(ref["role"]==role and ref["physical_spin_time"] is None and
                chain[-1]["time_s"]==first["probe_start_s"] and
                chain[-1]["resumed"]==first["block_io_resume"] and
                sum(x["delta_reads"] for x in chain)==first["sampled_reads_delta"] and
                len(chain)==first["probes"], "wake summary")
        by_role.append(dict(role=role,initial_probe_s=snapshots["snapshots"][2*role]["members"][role]["probe_at"],
                            steps=chain,refresh_reason=None,physical_spin_time=None))
    return by_role


def what_if(snapshots):
    """Hold only observed power, clock and completion inputs fixed until spin."""
    out = []
    for role in (0,1):
        m = snapshots["snapshots"][2*role]["members"][role]
        state = Drive((role,1,"v1"),tuple(m["stats"]),S,m["probe_at"],m["last_activity"],
                      m["power_probes"],m["wakes"],m["wake_cause"],attempts=m["attempts"])
        for row in snapshots["snapshots"][2*role+1:]:
            m = row["members"][role]
            if m["probe_at"]!=row["publication_s"] or m["probe_at"]==state.probe_at:
                continue
            state,flags = observe(state,m["probe_at"],m["power"],m["stats"],remember=True)
            if state.power==P:
                out.append(dict(role=role,label=row["label"],new_wake_count=state.wakes,
                                last_wake_cause=state.wake_cause,bridged=flags["bridged"],
                                extra_smart_attempts=None))
                break
    return out


def run(path, activity, age_at_standby, action, remember, *, replacement=False):
    """Illustrative 33 s spacing; unobserved values below are hypotheses."""
    start = 3335
    require(path in ("SP","SUP") and activity in ("none","first","second"),"scenario")
    require(path=="SUP" or activity!="second", "absent second sample")
    identity = (0,7,"v7")
    state = Drive(identity,(0,0,0,0,0),U,None)
    state,_ = observe(state,start,S,state.stats,remember=remember)
    stamp = start-age_at_standby if age_at_standby is not None else None
    steps = []
    for i,answer in enumerate(([U] if path=="SUP" else [])+[P]):
        t = start+(i+1)*33
        changed = activity==("first","second")[i]
        stats = (state.stats[0]+12*int(changed),0,0,0,0)
        if replacement and answer==P:
            identity = (0,8,"v8")
            stamp = None
        state,obs = observe(state,t,answer,stats,identity=identity,remember=remember)
        decision_now = decision(state,obs,t,action=action,stamp=stamp,last_attempt=stamp,
                                native_until=start+1860)
        result = outcome(state,decision_now,t,stamp)
        steps.append(dict(offset_s=t-start,power=state.power,observed_wakes=state.wakes,
                          last_wake_cause=state.wake_cause,**obs,why=decision_now["reason"],member_wake=decision_now["member_wake"],
                          **{k:result[k] for k in ("attempts_delta","acquisitions_delta","protection_attr")}))
    return steps


def matrix():
    for path,activity,age,caller in product(("SP","SUP"),("first","second","none"),
                                            (5,2200,None),("thermal","sample")):
        if path=="SP" and activity=="second":
            continue
        yield dict(path=path,activity=activity,initial_smart_age_s=age,caller=caller,
                   original=run(path,activity,age,caller,False),
                   variant=run(path,activity,age,caller,True))


def report(root):
    data = []
    for name,pin in PINS.items():
        raw = (root/name).read_bytes()
        require(sha256(raw).hexdigest()==pin,"unverified "+name)
        data.append(json.loads(raw))
    return dict(schema="sata02-unknown-v1",source=SOURCE,inputs=PINS,fit_allowed=False,
                variant_sha256=VARIANT_SHA,promotion=False,observed=replay(*data),
                hypothetical=dict(power_inputs_held_fixed=what_if(data[0]),assumptions=dict(
                    standby_s=3335,spacing_s=33,smart_minutes=30,role=0,
                    initial_attempt_equals_cache_stamp=True,successful_smart_if_attempted=True,
                    timer_window_open_at_decision=True,no_maintenance_fault_or_md_activity=True,
                    standby_bridge_s=75,never_extend_issued_deadlines=True),
                    cases=list(matrix()),replacement=run("SUP","first",5,"thermal",True,replacement=True)))


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    print(json.dumps(report(parser.parse_args().directory),indent=2,sort_keys=True))
