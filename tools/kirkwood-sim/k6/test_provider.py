import unittest
from .provider import children,evidence,pairs
from .migrate import missing


class Checks(unittest.TestCase):
    def test_partial_workers(self):
        def sample(n):
            return dict(begin_ns=n*10**9,tasks=[dict(ordinal=1,role="child",utime=10+n,stime=n*2,cutime=90+n)])
        w=dict(clock="nas-monotonic",missed=0,unstable=0,observer_cpu_at_last_ns=4,records=[sample(0),sample(1)],adjacent=[dict(first=0,last=1,matched=[1])],
               coverage="adjacent_only",child_matches=1,child_cpu_ns=30_000_000,elapsed_ns=10**9,
               clk_tck=100,samples=2,exit_code=0)
        self.assertEqual(children(w)["user_ns"],10_000_000)
        self.assertEqual(children(w)["system_ns"],20_000_000)
        w["records"][1]["tasks"][0]["ordinal"]=2
        with self.assertRaisesRegex(ValueError,"identity"):
            children(w)

    def test_provider(self):
        ev=dict(provider_actual="cesa_for_observed_full_size",proof_reference="p",
                trace_whole_connection=True,same_window_start=False,proof_scope="same_selector_and_cap",
                operations=[dict(event="encrypt",bytes=122960,count=2)],
                successful_encrypt_full_size=2,full_size_fallbacks=0,read_full_completions_in_window=2)
        w=dict(provider=ev["provider_actual"],read_max_bytes=122880,
               cesa_trial=dict(arm="afalg",mode="timed",provider_evidence=ev))
        proofs={"p":("afalg",122880)}
        self.assertEqual(evidence(w,proofs)["class"],"confirmed_cesa_full_size")
        ev["operations"].append(dict(event="encrypt-busy-fallback",bytes=122960,count=1))
        with self.assertRaisesRegex(ValueError,"inconsistent"):
            evidence(w,proofs)
        ev["full_size_fallbacks"]=1
        ev["provider_actual"]=w["provider"]=None
        self.assertEqual(evidence(w,proofs)["class"],"mixed")
        w["cesa_trial"]["provider_evidence"]=None
        w["irq"]={"37":235800}
        self.assertEqual(evidence(w,proofs)["class"],"unknown")

    def test_no_pair_across_restarts(self):
        a=dict(run_id="r",session_id="s9",pair_id="p",replica=1,nfs_offer_Bps=0,arm="software",
               mode="timed",read_max_bytes=122880)
        rows=list(pairs([a,dict(a,session_id="s11",arm="afalg")]))
        self.assertEqual([x["eligible"] for x in rows],[False,False])
        self.assertEqual(list(missing({"p":[1,{"n":None}]})),["/p/1/n"])
