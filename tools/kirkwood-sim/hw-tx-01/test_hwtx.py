import unittest
from pathlib import Path
import importlib.util
import json

spec = importlib.util.spec_from_file_location('hwtx_replay', Path(__file__).with_name('replay.py'))
hw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hw)


class HWTx(unittest.TestCase):
    def test_driver_rounding(self):
        self.assertEqual(hw.request(200000000,1500),
            dict(rate=320, rounded_mtu_blocks=6, capacity_blocks=65535,
                 queue_initial='0x500000', queue_config='0x3fffd40'))
        self.assertEqual(hw.request(200000000,1537)['rounded_mtu_blocks'], 7)
        self.assertEqual(hw.request(200000000,1536)['rounded_mtu_blocks'], 6)
        self.assertEqual(hw.request(200000000,1500,900000000,16384)['rate'], 288)

    def test_no_credit(self):
        with self.assertRaises(ValueError):
            hw.discrete(90, 0, 90, 1536)

    def test_finite_supply(self):
        for overhead in [90,66]:
            self.assertEqual(hw.discrete(90, 0, overhead)[0], 88880414)
            self.assertGreater(hw.discrete(None, 0, overhead)[0], 71302144)
        self.assertLess(hw.discrete(90, 0, 90)[1], hw.discrete(90, 0, 66)[1])

    def test_incomplete_or_wrong_clock(self):
        clocks = Path(__file__).resolve().parents[3]/'wiki/docs/testing/evidence/hw-tx-01/v1/clocks.json'
        rows = json.loads(clocks.read_text())
        hw.validate(rows)
        for replacement in [rows[1], dict(rows[0],t_clk_Hz=133000000)]:
            with self.assertRaises(ValueError):
                hw.validate([replacement]+rows[1:])


if __name__ == '__main__':
    unittest.main()
