# SPDX-License-Identifier: GPL-3.0-or-later
"""Counterexamples and reference contracts. Full fixture replay is explicit."""
import json
from pathlib import Path
from unittest import TestCase

from . import FLAGS, LIVE, REOPEN, proposed, ranges

E = Path(__file__).resolve().parents[4] / "wiki/docs/testing/evidence/diag-v3/v2"
CLEAN = ("in_sync", "", "")


class ResidualHealth(TestCase):
    def test_geometry(self):
        for text in LIVE, REOPEN:
            self.assertEqual(ranges(text), [[32768, 34688]])
        self.assertEqual(ranges(LIVE, REOPEN), [[32768, 34688]])
        self.assertEqual(ranges("3 2\n0 2\n"), [[0, 2], [3, 5]])

    def test_unknown(self):
        for value in (None, "0 0\n", "0 2", "0 -1\n", "1 1\n"*1024,
                      "18446744073709551615 2\n"):
            with self.assertRaises(ValueError):
                ranges(value)
            self.assertFalse(proposed(CLEAN, ("in_sync", value, ""))["no_member_veto"])
        self.assertEqual(proposed(CLEAN, ("in_sync", None, ""))["redundancy"], "unknown")

    def test_veto(self):
        for state in ((FLAGS, "", ""), ("in_sync", "", LIVE), ("in_sync", REOPEN, ""),
                      ("in_sync,want_replacement", "", ""), ("write_error,in_sync", "", "")):
            for pair in ((CLEAN, state), (state, CLEAN)):
                decision = proposed(*pair)
                self.assertEqual(decision["redundancy"], "at_risk")
                self.assertFalse(decision["no_member_veto"])
                self.assertEqual(decision["integrity"], "unverified")
        self.assertTrue(proposed(CLEAN, CLEAN)["no_member_veto"])

    def test_projection(self):
        guest = json.loads((E/"residual.json").read_text())
        replay = json.loads((E/"health.json").read_text())
        for n in (1, 2):
            self.assertEqual(guest["private_sha256"][f"console{n}"], replay[f"g13_console{n}"])
        for src, key, disk, expected in (
                ("1.baseline", "control", "sdb", CLEAN),
                ("1.latent", "latent", "sdd", (FLAGS, LIVE, "")),
                ("1.reassembled", "reopened_ro", "sdd", ("in_sync", REOPEN, "")),
                ("2.reboot-ro", "reopened_ro", "sdd", ("in_sync", REOPEN, "")),
                ("2.reboot-rw", "reopened_rw", "sdd", ("in_sync", REOPEN, "")),
                ("2.restored", "restored", "sde", CLEAN)):
            frame = guest["states"][src]
            self.assertEqual(frame["status"], "[UU]")
            r = replay["observations"][key]
            d = frame["devices"][disk]
            self.assertEqual(d["state"], expected[0])
            self.assertEqual(d["unacknowledged_bad_blocks"], [])
            self.assertEqual("".join(f"{a} {b}\n" for a, b in d["bad_blocks"]), expected[1])
            self.assertEqual(r["proposed"], proposed(expected, CLEAN))
            self.assertEqual(r["thermal"], r["shell"])
            self.assertEqual(r["thermal"]["state"], "healthy")
            self.assertEqual(r["dashboard"]["summary"], "RAID Regolare")
            self.assertEqual(r["dashboard"]["bay"], "Sincronizzato")
            self.assertEqual(r["dashboard"]["grade"], "attention" if key == "reopened_ro" else "good")
            self.assertEqual(r["fallback_full"], key == "latent")
            self.assertEqual(r["protection"], dict(missing=0, tolerance_remaining=1))
            for flag in ("maintenance_topology", "verify_active_members_complete"):
                self.assertEqual(r["checks"][flag], key != "latent")
            for flag in ("boot_metadata", "rw_metadata"):
                self.assertEqual(r["checks"][flag], expected == CLEAN)
            self.assertTrue(r["checks"]["cold_metadata"])
