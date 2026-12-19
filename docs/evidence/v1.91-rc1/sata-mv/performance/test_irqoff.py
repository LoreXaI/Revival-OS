import unittest
from irqoff import summarize


def event(t, name):
    return f"  task-101 [000] d...1  10.{t:06d}: irq_{name}: caller=x parent=y"


class IrqOff(unittest.TestCase):
    def test_pairs(self):
        rows = [event(i, n) for i, n in [(0, "enable"), (1, "disable"), (4, "enable"),
                                         (8, "disable"), (10, "enable"), (15, "disable")]]
        result = summarize(rows)
        self.assertEqual((result["pairs"], result["sum_ns"], result["irqoff_p50_ns"],
                          result["irqoff_p99_ns"]), (2, 5000, 2000, 3000))
        self.assertTrue(result["skipped_initial_enable"] and result["skipped_final_disable"])

    def test_reject(self):
        rows = [event(1, "disable"), event(2, "enable")]
        for extra in ("LOST 12 EVENTS", event(3, "enable"), event(0, "disable"),
                      event(3, "disable").replace("000]", "001]")):
            with self.assertRaises(ValueError):
                summarize([*rows, extra])


if __name__ == "__main__":
    unittest.main()
