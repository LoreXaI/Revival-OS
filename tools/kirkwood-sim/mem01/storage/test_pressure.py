import os
import unittest

from pressure import Memory, run, FRAME, FRAMES, NET_EACH, PAGE, RAM
from replay import arbiter


class Model(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bus = arbiter(os.environ["MEM_REPO"])

    def test_map_lifetime(self):
        m = Memory(4)
        m.get(0,"old",4)
        m.map(1,"old")
        with self.assertRaises(ValueError):
            m.put(2,"old")
        with self.assertRaises(ValueError):
            m.get(2,"new",1)
        with self.assertRaises(ValueError):
            m.map(2,"old")
        m.unmap(3,"old")
        m.put(4,"old")
        with self.assertRaises(ValueError):
            m.map(5,"old")
        m.finish()
        self.assertEqual((m.page_ns,m.mapped_ns),(16,8))

    def test_threshold(self):
        for chunk,minimum in ((32,64),(8,16),(0,12)):
            for margin in (-1,0,1):
                row=run(self.bus,"high",3200000,2000,0,RAM-minimum-margin,chunk,"copy")
                self.assertEqual(row["minimum_pages"],minimum)
                if margin<0:
                    self.assertEqual(row["status"],"not_admissible")
                    self.assertNotIn("cpu_ns",row)
                else:
                    self.assertEqual(row["status"],"completed")
                    self.assertLessEqual(row["peak_pages"],minimum+margin)
                    self.assertLessEqual(row["peak_mapped"],row["peak_pages"])

    def test_same_payload(self):
        for mode,extra in (("copy",2),("aligned",1),("loan",0)):
            for chunk in (0,8,32):
                row=run(self.bus,"low",50000,100,0,0,chunk,mode)
                self.assertEqual(row["tx_B"],1024**2)
                self.assertEqual(row["staging_B"],extra*1024**2)
                self.assertEqual(row["disk_B"],2*1024**2 if chunk else 0)
                self.assertEqual(row["mapped_pages"],(512 if chunk else 0)+(384 if mode=="loan" else 256))
                self.assertEqual(row["sync_cpu_ns"],2*row["mapped_pages"]*100)
                self.assertEqual(row["raid_last_ns"] is None,chunk==0)

    def test_outstanding(self):
        small,large = (run(self.bus,"low",hold,100,0,0,0,"loan") for hold in (50000,3200000))
        self.assertEqual(small["peak_pages"],8)
        self.assertGreater(large["peak_pages"],small["peak_pages"])
        self.assertEqual(large["mapped_ns"],small["mapped_ns"])
        self.assertEqual(large["page_ns"]-small["page_ns"],3150000*6*FRAMES*NET_EACH)
        self.assertGreater(large["tail_pages"],0)
        self.assertEqual(small["tail_pages"],0)

    def test_worker_marginal(self):
        left,right=(run(self.bus,"high",3200000,2000,w,64-w,32,"aligned") for w in (0,32))
        for field in left:
            if field not in ("worker_pages","rx_delta_pages"):
                self.assertEqual(left[field],right[field])

    def test_pressure_delays_without_loss(self):
        r=run(self.bus,"high",3200000,2000,32,96,8,"copy")
        self.assertEqual(r["peak_pages"],16)
        self.assertGreater(r["blocked"],0)
        self.assertGreater(r["drain_ns"],0)
        self.assertGreater(r["raid_last_ns"],FRAME)
        self.assertEqual(r["disk_B"],2*FRAMES*32*PAGE)


    def test_selective_under_zero_contention(self):
        for profile,threshold in (("low",3554),("high",10466)):
            baseline=run(self.bus,profile,50000,100,0,0,0,"copy")
            for reverse in (0,1):
                for margin in (-1,0,1):
                    alt=run(self.bus,profile,50000,100,0,0,0,"aligned",
                            pin=threshold+margin,reverse=reverse)
                    self.assertEqual(alt["cpu_ns"]-baseline["cpu_ns"],margin*128)

    def test_late_mapping_guard(self):
        m = Memory(4)
        m.get(3,"pair",4)
        with self.assertRaises(ValueError):
            m.map(2,"pair")
        m.map(3,"pair")
        m.unmap(4,"pair")
        with self.assertRaises(ValueError):
            m.unmap(5,"pair")
        m.put(6,"pair")
        m.finish()


if __name__=="__main__":
    unittest.main()
