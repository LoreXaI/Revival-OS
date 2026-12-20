# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from core.timed import Timed
from profiles.sim05 import phase_case
from profiles.workloads import shifted
from .application import Application, MIB, KIB, STOCK, STREAM, geometry, SECOND
from .ethernet import PHASES, STAGES, SEEDS, POSITIONS, TimedMain
from .__main__ import geometry_check, generate


class Tests(unittest.TestCase):
    def test_isolated_k5(self):
        for phase in PHASES:
            case = phase_case(phase, 17, "high")
            for stage in STAGES:
                control = Timed(stage,profile="high").run(case.events,case.horizon)
                timed = TimedMain(stage,profile="high").run(case.events,case.horizon)
                self.assertEqual(control.stats,timed.stats)
                self.assertEqual(control.decisions,timed.decisions)

    def test_shift(self):
        a,b = [TimedMain("c2").run(shifted(t),100000) for t in (2000,60000)]
        self.assertEqual(a.clock.totals,b.clock.totals)
        self.assertEqual(a.delays["app"][0]-b.delays["app"][0],6240)

    def test_timing(self):
        cases = []
        for main in POSITIONS:
            for mask in POSITIONS:
                t = TimedMain("c2",rx_usec=0,main_pct=main,mask_pct=mask)
                t.run([(0,"rx",1)],100000)
                d = t.decisions[0]
                self.assertEqual(d["main_ns"][0],7460 + 370 * main//100)
                self.assertEqual(d["write_ns"],7830 + 220 * mask//100)
                cases.append(d["cpu_ns"])
        self.assertEqual(len(set(cases)),1)

    def test_late_main(self):
        for main in POSITIONS:
            sample = 7460 + 370 * main//100
            for mask in POSITIONS:
                for first in (False,True):
                    for dt in (-1,0,1):
                        t = TimedMain("c2", rx_usec=0, main_pct=main, mask_pct=mask,
                                      cpu_first=first)
                        t.run([(0,"rx",1),(sample+dt,"tx",1)],200000)
                        d = t.decisions[0]
                        late = dt>0 or (dt==0 and first)
                        self.assertEqual(d["main_ns"][0],sample)
                        self.assertEqual(d["ext_ns"],[] if late else [7830])
                        self.assertEqual(d["delta"]["tx"],int(not late))
                        self.assertEqual(t.stats["irq_eth"],1+int(late))
                        self.assertEqual(t.stats["tx_descriptors"],1)
                        self.assertEqual(t.status,"success")

    def test_no_collection(self):
        for stage in STAGES:
            for main in POSITIONS:
                for mask in POSITIONS:
                    t = TimedMain(stage, main_pct=main, mask_pct=mask)
                    t.run([(0,"tx",65)],200000)
                    a,b = t.decisions
                    self.assertEqual(a["main_ns"],[])
                    self.assertEqual(a["ext_ns"],[])
                    self.assertEqual(a["delta"]["tx"],64)
                    self.assertEqual(a["delta"]["returned"],64)
                    for key in ("request_ns","result","write_ns"):
                        self.assertIsNone(a[key])
                    self.assertEqual(len(b["main_ns"]),1)
                    self.assertEqual(b["ext_ns"],[])
                    self.assertEqual(b["delta"]["tx"],1)
                    self.assertTrue(b["result"])
                    self.assertLessEqual(b["request_ns"],b["write_ns"])
                    self.assertEqual(t.status,"success")

    def test_arbiter_identity(self):
        with TemporaryDirectory() as root:
            out = Path(root)/"new"
            with self.assertRaisesRegex(ValueError,"unexpected SATA-06"):
                generate(out,Path(__file__))
            self.assertFalse(out.exists())

    def test_ccm(self):
        self.assertEqual(len(geometry_check()),3)
        self.assertTrue(geometry(120*KIB)["under_stock_limit"])
        self.assertFalse(geometry(128*KIB)["under_stock_limit"])
        self.assertEqual(geometry(128*KIB,STREAM)["stream_residue_bytes"],32848)
        self.assertEqual(geometry(4096,STOCK,measured_message=4520)["message_bytes"],4520)
        with self.assertRaises(ValueError):
            geometry(4096,"cesa")

    def test_conservation(self):
        a=Application(256*KIB,"free",SEEDS[0],horizon=SECOND,trace=True)
        s=a.run()
        self.assertEqual(sum(s["cpu_by_stage_ns"].values()),SECOND)
        self.assertLessEqual(s["smb_local_bytes"],s["smb_callback_bytes"])
        self.assertLessEqual(s["smb_callback_bytes"],s["smb_tcp_bytes"])
        self.assertEqual(s["charged"],16)
        self.assertLess(a.tcp[0],a.callback[0])
        self.assertLessEqual(a.callback[0],a.local[0])

    def test_window_boundaries(self):
        for nfs in ("8","free"):
            for read in (256*KIB,8*MIB):
                ref = Application(read,nfs,SEEDS[0],horizon=18*SECOND)
                ref.run()
                for instant in (ref.tcp[0],ref.callback[0],ref.local[0]):
                    for end in (instant-1,instant):
                        a=Application(read,nfs,SEEDS[0],horizon=end)
                        s=a.run()
                        self.assertEqual(sum(s["cpu_by_stage_ns"].values()),end)
                        self.assertEqual(s["cpu_ns"]+s["cpu_by_stage_ns"].get("idle",0),end)
                        self.assertEqual(s.get("smb_tcp_bytes",0),
                                         256*KIB*sum(t<=end for t in ref.tcp))
                        self.assertEqual(s.get("smb_callback_bytes",0),
                                         read*sum(t<=end for t in ref.callback))
                        self.assertEqual(s.get("smb_local_bytes",0),
                                         read*sum(t<=end for t in ref.local))
                        self.assertEqual(s["smb_pending_bytes"],s["charged"]*64*KIB)
                        self.assertEqual(s.get("nfs_bytes",0)+a.nfs_live*256*KIB,
                                         s["nfs_issued_bytes"])

    def test_censored_visibility(self):
        s=Application(256*KIB,"free",SEEDS[0],depth=1,horizon=116256036).run()
        self.assertEqual(s["smb_pending_bytes"],0)
        self.assertEqual(s["smb_local_bytes"],0)
        self.assertEqual(s["smb_unobserved_bytes"],256*KIB)
        self.assertEqual(s["nfs_pending_bytes"],MIB)
        self.assertTrue(s["censored"])

    def test_censor(self):
        s=Application(8*MIB,"8",SEEDS[1],horizon=1234).run()
        self.assertTrue(s["censored"])
        self.assertEqual(s["charged"],512)
        self.assertEqual(s["status"],"no_progress")
        self.assertIsNone(s["irq_MiB"])
