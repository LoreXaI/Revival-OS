"""Small deterministic ownership and memory-pressure checks, no live devices."""
import unittest
from .pages import simulate, Returns, PAGE, FRAG_BYTES


def batch(n, lifetime=0, size=1500, clone=False, outside=False):
    return [(size,lifetime,outside,clone)]*n


class Tests(unittest.TestCase):
    def test_sizes(self):
        self.assertEqual(FRAG_BYTES,1824)
        control = simulate([],"R0",0,audit=True)
        self.assertEqual(control["peak_pages"],64)
        self.assertEqual(control["init"]["alloc"],8)
        self.assertEqual(control["peak_frags"],128)
        self.assertEqual(control["end_bytes"],64*PAGE+128*(4+192))
        self.assertEqual(simulate([],"R1",0,audit=True),control)
        pool = simulate([],"R2",32,audit=True)
        self.assertEqual(pool["end_ring"],128)
        self.assertEqual(pool["init"]["bulk"],2)
        self.assertEqual(pool["peak_pages"],128)
        self.assertEqual(pool["end_mapped"],128)
        self.assertEqual(pool["init"]["sync_dev"],128)
        self.assertTrue(pool["drained"])

    def test_error(self):
        for v,c in (("R0",8),("R2",0),("R1",32),("R3",16385)):
            with self.assertRaises(ValueError):
                simulate([],v,c)
        with self.assertRaises(ValueError):
            simulate([(1,batch(65))],"R1",0)
        with self.assertRaises(ValueError):
            simulate([(1,[(1531,1,False,False)])],"R2",8)
        with self.assertRaises(ValueError):
            simulate([(1,[(13,1,False,False)])],"R2",8)
        with self.assertRaises(ValueError):
            simulate([(3,[]),(2,[])],"R2",8)

    def test_direct_and_copy(self):
        w = [(0,batch(64,size=128))]
        plain = simulate(w,"R2",8,audit=True)
        self.assertEqual(plain["counts"]["local"],0)
        self.assertEqual(plain["counts"]["remote"],8)
        self.assertEqual(plain["counts"]["ring_full"],56)
        self.assertEqual(plain["counts"]["reused"],8)
        # 56 misses cause a fresh 64-page bulk. Eight spare pages stay cached.
        self.assertEqual(plain["rest_pages"],136)
        direct = simulate(w,"R2",8,napi_local=True,audit=True)
        self.assertEqual(direct["counts"]["local"],64)
        self.assertEqual(direct["rest_pages"],128)
        small = simulate(w,"R3",8,audit=True)
        self.assertEqual(small["counts"]["local"],64)
        self.assertEqual(small["counts"]["copies"],64)
        self.assertEqual(small["counts"]["copy_bytes"],64*128)
        self.assertEqual(small["counts"]["pages"],16)
        self.assertEqual(small["peak_pages"],144)
        self.assertEqual(small["rest_pages"],128)
        fail = simulate(w,"R3",8,copy_fail_at=2,audit=True)
        self.assertEqual(fail["counts"]["copies"],63)
        self.assertEqual(fail["counts"]["copy_fallback"],1)
        self.assertEqual(fail["counts"]["packets"],64)

    def test_scope_and_lifetime(self):
        w = [(2,batch(10,8,clone=True,outside=True)),(7,batch(5,1))]
        result = simulate(w,"R2",32,horizon_ns=9,audit=True)
        self.assertEqual(result["end_held"],10)
        self.assertEqual(result["end_clones"],0)
        self.assertEqual(result["outside"]["remote"],5)
        self.assertEqual(result["after"]["remote"],10)
        self.assertEqual(result["little"]["area_ns"],75)
        self.assertEqual(result["little"]["pool_hold_ns"],85)
        steady = simulate(w,"R2",32,horizon_ns=15,audit=True)
        self.assertEqual(steady["little"]["avg_pool_in_stack"],85/15)
        self.assertEqual(steady["little"]["rate_times_lifetime"],85/15)

    def test_fragment_overlap(self):
        for variant in ["R0","R1","R2","R3"]:
            w = [(0,batch(64,100,size=64,clone=True)), (10,batch(64,150,size=79))]
            r = simulate(w,variant,8 if variant in ("R2","R3") else 0,audit=True)
            self.assertEqual(r["end_held"],128)
            self.assertEqual(r["end_clones"],64)
            self.assertGreaterEqual(r["peak_refs"],320)
            self.assertEqual(r["peak_frags"],256 if variant in ("R0","R1") else 128 if variant=="R3" else 0)
            self.assertTrue(r["drained"])

    def test_transient_mapping(self):
        w = [(10,batch(64)),(20,batch(64))]
        a = simulate(w,"R2",64,audit=True)
        b = simulate(w,"R2",64,persistent=False,audit=True)
        self.assertEqual(a["counts"]["map"],0)
        self.assertEqual(a["counts"]["sync_cpu"],128)
        self.assertEqual(a["counts"]["sync_dev"],128)
        self.assertEqual(b["counts"]["map"],128)
        self.assertEqual(b["counts"]["unmap"],128)
        self.assertEqual(b["counts"]["sync_cpu"],0)
        self.assertEqual(b["counts"]["sync_dev"],0)

    def test_partial_refill_and_retry(self):
        r = simulate([(0,batch(64)),(100000000,[])],"R2",8,
                     fail_alloc_at=135,audit=True)
        self.assertEqual(r["max_deficit"],58)
        self.assertEqual(r["polls"][0]["failures"],1)
        self.assertEqual(r["end_ring"],128)
        for v,c in (("R0",0),("R2",64)):
            t = simulate([(0,batch(8)),(100000000,[])],v,c,persistent=False,
                         fail_map_at=129,audit=True)
            self.assertEqual(t["max_deficit"],8)
            self.assertEqual(t["counts"]["map_errors"],1)
            self.assertEqual(t["counts"]["publish"],8)
            self.assertEqual(t["end_ring"],128)
        partial = simulate([(0,batch(50,22))],"R2",8,fail_map_at=150,audit=True)
        self.assertEqual(partial["counts"]["map_errors"],1)
        self.assertEqual(partial["counts"]["failures"],0)
        self.assertEqual(partial["end_mapped"],191)

    def test_external_reference(self):
        w = [(0,[(500,3,True,True,11)])]
        r = simulate(w,"R2",8,horizon_ns=5,audit=True)
        self.assertEqual(r["end_detached"],1)
        self.assertEqual(r["counts"]["rejected"],1)
        self.assertEqual(r["outside"]["unmap"],1)
        self.assertEqual(r["after"]["free"],1)
        self.assertEqual(r["end_mapped"],r["end_pages"]-1)
        copy = simulate([(1,[(64,0,False,False,1)])],"R3",8,audit=True)
        self.assertEqual(copy["end_detached"],1)
        self.assertEqual(copy["end_mapped"],128)
        self.assertEqual(copy["end_pages"],129)
        self.assertEqual(r["end_held"],0)
        self.assertEqual(r["end_clones"],0)

    def test_budget_and_pressure(self):
        w = [(0,batch(64,100)),(10,batch(64,100)),(20,batch(64,100)),(110,[])]
        for variant,cap in (("R0",0),("R2",16)):
            r = simulate(w,variant,cap,budget_pages=128 if cap else 64,order=0,audit=True)
            self.assertEqual(r["counts"]["drops"],64)
            self.assertEqual(r["max_deficit"],128)
            self.assertEqual(r["end_ring"],64)
            self.assertLessEqual(r["peak_pages"],128 if cap else 64)
        r = simulate([(0,batch(4))],"R2",8,reject_every=2,audit=True)
        self.assertEqual(r["counts"]["rejected"],2)
        self.assertEqual(r["counts"]["remote"],2)

    def test_tombstones(self):
        q = Returns(33)
        for i in range(33):
            self.assertTrue(q.put(i))
        for i in range(15):
            self.assertEqual(q.take(),i)
        self.assertFalse(q.put(33))
        self.assertEqual(q.take(),15)
        self.assertTrue(q.put(33))

    def test_pressure_order_zero(self):
        q = simulate([],"R0",0,order=0,audit=True)
        self.assertEqual(q["init"]["alloc"],64)
        self.assertEqual(q["peak_pages"],64)

    def test_no_observer_effect(self):
        w = [(i*20,batch(33,50 if i%2 else 1,70 if i%3 else 900,True)) for i in range(9)]
        for variant,cap in (("R0",0),("R1",0),("R2",33),("R3",33)):
            r = simulate(w,variant,cap)
            self.assertEqual(r,simulate(w,variant,cap,audit=True))
            for field,n in r["counts"].items():
                self.assertEqual(n,r["outside"][field]+sum(p[field] for p in r["polls"]))

    def test_capacity_discontinuity(self):
        # Warm up one sub-batch. 15 retired slots cannot be refilled on the
        # 32-slot queue until consumption reaches its invalidation watermark.
        w = [(0,batch(15)),(1000000,batch(31))]
        a,b,c = (simulate(w,"R2",n,audit=True) for n in (31,32,46))
        self.assertEqual(a["counts"]["ring_full"],0)
        self.assertEqual(b["counts"]["ring_full"],14)
        self.assertEqual(c["counts"]["ring_full"],0)
        self.assertEqual(b["counts"]["pages"],64)
        self.assertEqual(b["rest_cache"],50)
