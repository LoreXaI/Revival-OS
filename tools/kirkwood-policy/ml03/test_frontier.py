"""Small algebraic counterexamples. These fixtures never replay the simulator."""
import json
import unittest

from .frontier import analyse, TIMES


def sample(cpu=100, tx=20, rx=30, poll=50):
    m = dict.fromkeys(TIMES)
    m.update(status="success", drops=0, unmet={"tx": 0}, reasons=[],
             offered_bytes=1024, throughput_MiB_s=1, cpu_ns=cpu, available_ns=200-cpu,
             max_poll_ns=poll, tx_p95_ns=10, tx_p99_ns=tx, rx_p95_ns=15,
             rx_p99_ns=rx, refill_p95_ns=0, refill_p99_ns=0, irq=1, polls=2, alloc_errors=0)
    return m


def case(name, split="train", **arms):
    return dict(name=name, split=split, arms={"c2": sample(), **arms})


class Frontier(unittest.TestCase):
    def test_out_of_domain_never_changes_fixed(self):
        rows = [case("a", left=sample(90), right=sample(100)),
                case("b", left=sample(102), right=sample(95))]
        self.assertEqual(analyse(rows)["fixed"], "left")
        report = analyse(rows + [case("c", "test", left=sample(120), right=sample(10))])
        json.dumps(report, allow_nan=False)
        self.assertEqual(report["fixed"], "left")
        self.assertEqual(report["splits"]["train"]["fixed_vs_c2"]["mean_pct"], 4)
        self.assertEqual(report["splits"]["test"]["fixed_vs_c2"]["mean_pct"], -20)
        self.assertAlmostEqual(report["splits"]["test"]["oracle_vs_fixed"]["mean_pct"],
                               100 * 110 / 120)

    def test_invalid_is_never_zero_savings(self):
        failed = dict(reasons=["late_max_poll_ns"])
        report = analyse([case("x", a=sample(80), b=sample(50)),
                          case("y", a=sample(80), b=failed),
                          case("z", "validation", a=failed, b=sample())])
        self.assertEqual(report["train_eligible"], ["a", "c2"])
        val = report["splits"]["validation"]
        self.assertIsNone(val["oracle_vs_fixed"]["mean_pct"])
        self.assertEqual(val["oracle_vs_fixed"]["missing"], 1)
        self.assertEqual(val["oracle_vs_c2"]["mean_pct"], 0)

    def test_tradeoff(self):
        report = analyse([case("x", fast=sample(90, tx=21, poll=35),
                               short=sample(tx=18, poll=42), slow=sample(101, tx=16),
                               dominated=sample(102, tx=21, poll=55))])
        entry = report["cases"][0]
        self.assertEqual(set(entry["pareto"]), {"fast", "slow", "short"})
        self.assertEqual(entry["dominates_c2"], ["short"])
        train = report["splits"]["train"]
        self.assertEqual(train["equal"]["tx_p99_ns"]["max_pct"], 10)
        self.assertEqual(train["neutral"]["max_poll_ns"]["max_pct"], 30)
        self.assertEqual(train["no_tradeoff"]["max_poll_ns"]["max_pct"], 16)
        self.assertEqual(train["no_tradeoff"]["refill_p99_ns"]["zero_base"], 1)
        self.assertIsNone(train["neutral"]["refill_p99_ns"]["mean_pct"])
        self.assertEqual(train["neutral"]["sata_p99_ns"]["active"], 0)

    def test_equivalent_and_failed_control(self):
        rows = [case("x", a=sample(), b=sample()),
                case("y", a=sample(), b=sample(), c2={"reasons": ["incomplete"]})]
        report = analyse(rows)
        self.assertEqual(report["fixed"], "c2")
        self.assertEqual(report["splits"]["train"]["equivalent"], 2)
        self.assertEqual(report["splits"]["train"]["all_equivalent"], 1)
        self.assertEqual(len(report["excluded"]), 1)
        self.assertEqual(len(report["cases"][0]["pareto"]), 3)

    def test_unpaired_or_mismatched_work(self):
        for rows in ([], [case("x", "test")], [case("x"), case("x")],
                     [case("x"), case("y", a=sample())],
                     [case("x", a=dict(sample(), offered_bytes=500))],
                     [case("x", a=dict(sample(), tx_p99_ns=None))]):
            with self.assertRaises(ValueError):
                analyse(rows)
