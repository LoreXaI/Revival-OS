# SPDX-License-Identifier: GPL-3.0-or-later
"""Reduce one opportunistic H3 observation on the NAS uptime clock. No device I/O."""
import json
import sys
from pathlib import Path

FIELDS = ("reads", "read_sectors", "writes", "write_sectors", "discards",
          "discard_sectors", "flushes")
DEVICES = ("md", "part0", "whole0", "part1", "whole1")


def require(ok, label):
    if not ok:
        raise ValueError(label)


def interval(a, b):
    """Do not add whole-device and partition counters or difference queue depth."""
    changes = {}
    for key in DEVICES:
        x, y = a["stat"][key], b["stat"][key]
        d = {f: y[f] - x[f] for f in FIELDS}
        require(min(d.values()) >= 0, "counter reset")
        changes[key] = dict(d, depth=[x["in_flight"], y["in_flight"]])
    return dict(edges=[a["label"], b["label"]], changes=changes)


def evaluated(s):
    p = s["protection"]
    return (p["generation"] == p["history_id"] == p["receipt_id"] > 0
            and p["evaluated_at"] == p["receipt_at"] >= p["input_at"] == s["publication_s"]
            and p["mode"] == p["receipt_mode"] == "normal" and p["disks"] == 2
            and not p["capacity_rc"] and p["policy_match"] and p["current"] and not p["expired"]
            and all(not any(flags.values()) for flags in s["flags"])
            and not s["differences"])


def bounds(cmd, negative, positive):
    """Integer centiseconds truncate. Do not equate sampler start to probe completion."""
    c0, c1 = cmd
    p0, p1 = positive["uptime_cs"]
    left = negative["uptime_cs"][0]
    return dict(first_observed=positive["label"], last_negative=negative["label"],
                observed_cs=[max(0, p0 - c1 - 1), p1 + 1 - c0],
                observed_after_exit_cs=[max(0, p0 - c1 - 1), p1 + 1 - c1],
                transition_after_exit_cs=[max(0, left - c1 - 1), p1 + 1 - c1]
                if left > c1 else None,
                transition_cs=[max(0, left - c1 - 1), p1 + 1 - c0])


def member(rows, cmd, role):
    pre, post = rows[:2]
    base = pre["members"][role]
    require(pre["uptime_cs"][1] <= cmd[0] <= cmd[1] <= post["uptime_cs"][0], "clock")
    require(base["probe_at"] is not None and base["power"] == base["input_power"] == "standby" and evaluated(pre), "pre")
    name = "part" + str(role)
    whole = "whole" + str(role)
    d = interval(pre, post)["changes"]
    found = {k: None for k in ("power", "input", "evaluation", "fresh_attributes")}
    last = dict.fromkeys(found, pre)
    unknown, step, chain = False, None, []
    for s in rows:
        m = s["members"][role]
        state = m["power"], m["input_power"]
        if not chain or chain[-1][1:] != list(state):
            chain.append([s["label"], *state])
        if not found["power"] and m["power"] not in ("standby", "spinning"):
            unknown = True
        probes = m["power_probes"] - base["power_probes"]
        wakes = m["wakes"] - base["wakes"]
        require(min(probes, wakes) >= 0, "cache reset")
        spin = m["power"] == "spinning" and probes > 0 and m["probe_at"] is not None
        spin = spin and m["probe_at"] > base["probe_at"]
        published = (s["publication_s"] > pre["publication_s"] and m["input_power"] == "spinning")
        ack = (published and evaluated(s)
               and s["protection"]["generation"] != pre["protection"]["generation"])
        fresh = (published and m["attr_at"] is not None and m["attr_at"] * 100 >= cmd[0]
                 and 0 <= m["attribute_age_s"] <= 300 and m["firmware"] == "passed"
                 and m["health"] == "good")
        for k, yes in zip(found, (spin, published, ack, fresh)):
            if found[k]:
                continue
            if not yes:
                # A mixed publication is not proof of a negative.
                if (k == "power" or k == "input" or (evaluated(s) and not published)
                        or (k == "fresh_attributes" and m["attr_at"] is None)):
                    last[k] = s
                continue
            found[k] = bounds(cmd, last[k], s)
            if k == "power":
                step = dict(probes=probes, wakes=wakes, cause=m["wake_cause"] if wakes else None,
                            block_io_resume=(wakes == 1 and m["wake_cause"] == "block-io"
                                             and not unknown and probes == 1
                                             and m["last_activity"] == m["probe_at"]
                                             and m["stats"][:2] != base["stats"][:2]),
                            observed_intermediate_unknown=unknown,
                            probe_start_s=m["probe_at"], sampled_reads_delta=m["stats"][0]-base["stats"][0])
            if k == "evaluation":
                found[k]["generation"] = s["protection"]["generation"]
    return dict(role=role, command_cs=cmd, part_delta=d[name], disk_delta=d[whole],
                states=chain, observations=found, first_spin=step,
                observation_end_cs=rows[-1]["uptime_cs"][1] + 1 - cmd[0],
                physical_spin_time=None)


def reduce(data):
    require(data["same_identity"] is True and data["forced_refresh"] is False, "scope")
    rows = data["snapshots"]
    require(len(rows) >= 4 and len(data["commands_cs"]) == 2, "coverage")
    require([s["label"] for s in rows[:4]] == ["pre0", "post0", "pre1", "post1"], "edge order")
    require(len({s["label"] for s in rows}) == len(rows), "labels")
    for s in rows:
        start, end = s["uptime_cs"]
        l, r = s["stat_cs"]
        require(0 <= start <= l <= r <= end and len(s["members"]) == 2, "span")
        require(0 <= s["publication_s"] <= end//100, "publication time")
        for dev in DEVICES:
            require(all(type(v) is int and v >= 0 for v in s["stat"][dev].values()), "invalid stat")
        for m in s["members"]:
            require(m["probe_at"] is None or 0 <= m["probe_at"] <= end//100, "probe time")
    intervals = []
    for a, b in zip(rows, rows[1:]):
        require(a["uptime_cs"][1] <= b["uptime_cs"][0], "order")
        require(a["publication_s"] <= b["publication_s"] and
                a["protection"]["generation"] <= b["protection"]["generation"], "regression")
        for x, y in zip(a["members"], b["members"]):
            require(all(x[k] <= y[k] for k in ("wakes", "power_probes")), "cache regression")
        intervals.append(interval(a, b))
    quiet = all(not any(x["changes"]["md"][f] for f in FIELDS)
                and not any(x["changes"]["md"]["depth"]) for x in intervals)
    raid = rows[0]["raid_io"]
    stable = all(s["raid_io"] == raid and s["stat"]["md"]["reads"] == raid["reads"]
                 and s["stat"]["md"]["writes"] == raid["writes"] for s in rows)
    recent = raid["last_io"] is not None and rows[0]["uptime_cs"][0]//100 - raid["last_io"] <= 75
    members = [member(rows[2*i:], c, i) for i, c in enumerate(data["commands_cs"])]
    return dict(schema="sata02-wake-v1", intervals=intervals, members=members,
                md_counters_quiet=quiet, raid_cache_consistent=stable, recent_md_at_entry=recent,
                no_md_activity_observed=quiet and stable and not recent, fit_allowed=False)


if __name__ == "__main__":
    print(json.dumps(reduce(json.loads(Path(sys.argv[1]).read_bytes())), indent=2, sort_keys=True))
