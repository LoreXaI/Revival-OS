"""Synthetic event streams only. No sockets, cryptography or worker inputs."""
import unittest
from pathlib import Path
import re

from counterproof import EVENTS, FILE_BYTES, RX, TX, parse_trace, reduce_get


class Counterproof(unittest.TestCase):
    def setUp(self):
        self.base = dict(arm="afalg", read_cap_bytes=120 * 1024, verified_bytes=FILE_BYTES,
                         message_bytes_histogram={"122960": 136, "65616": 1},
                         client_message_bytes_histogram={112: 137},
                         env_verified=True, binary_verified=True, isolated=True, synthetic=True)
        self.trace = b"encrypt 122960\n" * 136 + b"encrypt 65616\n"

    def report(self, trace, **changes):
        return reduce_get(trace, **(self.base | changes))

    def test_whitelist_from_generator(self):
        gen = Path(__file__).resolve().parents[6]/"cesa/smb-ccm-transform-lab/prepare.py"
        names = re.findall(r'ccm_lab_(?:trace|trylock)\(ctx, "([a-z-]+)"', gen.read_text())
        self.assertEqual(set(names), set(EVENTS))

    def test_success_and_tail(self):
        result = self.report(b"decrypt 112\nencrypt 68\n" + self.trace)
        self.assertTrue(result["synthetic"] and result["trace_matches"] and result["wire_matches"])
        self.assertEqual(result["provider_actual"], "cesa")
        self.assertEqual(result["cesa_ops"], 137)
        self.assertEqual(result["cesa_message_bytes"], FILE_BYTES + 137*80)
        self.assertEqual(result["data_parts"][1]["cesa_ops"], 1)
        self.assertEqual(result["events"][0]["direction"], RX)
        self.assertEqual(result["events"][1]["direction"], TX)

    def test_software_requires_distinct_evidence(self):
        result = self.report(b"", arm="software")
        self.assertEqual(result["provider_actual"], "nettle")
        self.assertEqual(result["evidence"], "environment_and_binary")
        self.assertIsNone(result["trace_matches"])
        self.assertEqual(result["cesa_ops"] + result["fallback_ops"], 0)
        for flag in ("env_verified", "binary_verified", "isolated"):
            self.assertIsNone(self.report("", arm="software", **{flag: False})["provider_actual"])
        self.assertIsNone(self.report(self.trace, arm="software")["provider_actual"])
        self.assertIsNone(self.report(b"")["provider_actual"])

    def test_matched_mixed_reasons(self):
        trace = (b"encrypt 122960\n"*135 + b"encrypt-transport-fallback 122960\n"
                 b"encrypt-busy-fallback 65616\ndecrypt-busy-fallback 112\n")
        result = self.report(trace)
        self.assertEqual(result["provider_actual"], "mixed")
        self.assertEqual(result["fallback_ops"], 2)
        self.assertEqual(result["fallback_message_bytes"], 122960 + 65616)
        self.assertEqual(result["data_parts"][1]["fallback_ops"], 1)
        self.assertEqual(result["data_parts"][1]["cesa_ops"], 0)

    def test_shape_needs_direction(self):
        kw = dict(read_cap_bytes=128*1024, message_bytes_histogram={131152: 128})
        trace = b"shape-fallback 131152\n" * 128
        result = self.report(trace, **kw)
        self.assertEqual(result["provider_actual"], "nettle")
        self.assertEqual(result["fallback_ops"], 128)
        for opposite in (None, {}, {131152: 1}):
            ambiguous = self.report(trace, **kw, client_message_bytes_histogram=opposite)
            self.assertIsNone(ambiguous["provider_actual"])
            self.assertIsNone(ambiguous["events"][0]["direction"])

    def test_reject_weak_evidence(self):
        for trace in (self.trace.replace(b"65616", b"122960"), self.trace + b"encrypt 65616\n",
                      self.trace.replace(b"encrypt 65616", b"decrypt 65616"),
                      self.trace + b"encrypt 65536\n", self.trace + b"auth-rejected 112\n",
                      self.trace + b"missing-driver 0\n"):
            with self.subTest(length=len(trace)):
                self.assertIsNone(self.report(trace)["provider_actual"])
        for kw in (dict(message_bytes_histogram={122960: 137}), dict(verified_bytes=0),
                   dict(binary_verified=False), dict(isolated=False), dict(env_verified=False)):
            self.assertIsNone(self.report(self.trace, **kw)["provider_actual"])

    def test_malformed_input(self):
        for record in (b"unknown 10\n", b"encrypt 0", b"encrypt 131152\n", b"missing-driver 1\n",
                       b"encrypt 10\r\n", b"encrypt -1\n", b"decrypt  1\n", b"encrypt 10 extra\n",
                       b"shape-fallback 4294967296\n", b"\n", b"\xff", b" "*1048577):
            with self.assertRaises(ValueError):
                parse_trace(record)
        for hist in ({1: 0}, {"01": 1}, {"112": 1, 112: 1}, {True: 1}, {12: True}):
            with self.assertRaises(ValueError):
                self.report(self.trace, message_bytes_histogram=hist)


if __name__ == "__main__":
    unittest.main()
