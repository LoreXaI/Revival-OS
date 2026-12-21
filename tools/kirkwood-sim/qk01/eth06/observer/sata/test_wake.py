# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
if __package__:
    from . import wake
else:
    import wake


def fixture():
    rows = []
    for i, t in enumerate([10000, 10110, 10200, 10310, 10700, 11100]):
        up = i == 5
        p = "spinning" if up else "standby"
        members = [dict(power=p, input_power=p, wakes=int(up), wake_cause="block-io",
                        power_probes=10+int(up), probe_at=110 if up else 98,
                        last_activity=110 if up else None, stats=[int(up), 0, 0, 0, 0], attr_at=110 if up else None,
                        attribute_age_s=1 if up else None, firmware="passed", health="good")
                   for _ in range(2)]
        stat = {d: dict.fromkeys((*wake.FIELDS, "in_flight"), 0) for d in wake.DEVICES}
        for j in range(2):
            if i >= 1 + 2*j:
                for k in ("whole", "part"):
                    stat[k+str(j)].update(reads=1, read_sectors=8)
        g = 100 + int(up)
        pub = 110 if up else 98
        proof = dict(generation=g, history_id=g, receipt_id=g, evaluated_at=pub,
                     receipt_at=pub, input_at=pub, mode="normal", receipt_mode="normal",
                     disks=2, capacity_rc=0, policy_match=True, current=True, expired=False)
        rows.append(dict(label=["pre0","post0","pre1","post1","wait0","wait1"][i], uptime_cs=[t, t+3], stat_cs=[t, t+1],
                         stat=stat, raid_io=dict(reads=0, writes=0, last_io=None),
                         members=members, protection=proof, publication_s=pub,
                         differences=[], flags=[dict(pending=False, overflow=False)]))
    return dict(same_identity=True, forced_refresh=False, snapshots=rows,
                commands_cs=[[10005, 10108], [10205, 10308]])


class TestWake(unittest.TestCase):
    def test_intervals(self):
        r = wake.reduce(fixture())
        self.assertTrue(r["no_md_activity_observed"])
        a, b = r["members"]
        self.assertEqual(a["observations"]["power"]["transition_cs"], [591, 1099])
        self.assertEqual(b["observations"]["evaluation"]["observed_cs"], [791, 899])
        self.assertEqual(b["part_delta"]["read_sectors"], 8)
        self.assertEqual(a["observations"]["power"]["observed_after_exit_cs"], [991, 996])
        self.assertTrue(a["first_spin"]["block_io_resume"])
        self.assertIsNone(b["physical_spin_time"])

    def test_unknown(self):
        f = fixture()
        f["snapshots"][4]["members"][0]["power"] = "unknown"
        self.assertFalse(wake.reduce(f)["members"][0]["first_spin"]["block_io_resume"])

    def test_mixed(self):
        f = fixture()
        f["snapshots"][-1]["protection"]["history_id"] -= 1
        obs = wake.reduce(f)["members"][1]["observations"]
        self.assertIsNotNone(obs["input"])
        self.assertIsNone(obs["evaluation"])

    def test_censored(self):
        f = fixture()
        f["snapshots"].pop()
        self.assertIsNone(wake.reduce(f)["members"][1]["observations"]["power"])

    def test_md(self):
        for key in ("reads", "flushes", "in_flight"):
            f = fixture()
            f["snapshots"][-1]["stat"]["md"][key] += 1
            self.assertFalse(wake.reduce(f)["no_md_activity_observed"])
        f = fixture()
        for row in f["snapshots"]:
            row["raid_io"]["last_io"] = 25
        self.assertFalse(wake.reduce(f)["no_md_activity_observed"])

    def test_reject(self):
        for edit in (lambda f: f.update(same_identity=False), lambda f: f.update(forced_refresh=True),
                     lambda f: f["commands_cs"][1].reverse(),
                     lambda f: f["snapshots"][-1]["stat"]["whole0"].update(reads=0)):
            f = fixture()
            edit(f)
            with self.assertRaises(ValueError):
                wake.reduce(f)
