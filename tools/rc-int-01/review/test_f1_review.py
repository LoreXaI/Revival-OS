"""Synthetic ordering tests for a provisional review, no physical data."""
import unittest
from types import SimpleNamespace
from f1_review import IMAGES, compare, index


class Replicates(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(step=i, image=image, phase="F1", load="download-ack",
                          replicate=r, run_id=f"r{r}-1", payload=10*i+r)
                     for i, image in enumerate(IMAGES, 1) for r in (1, 2, 3)]

    def test_reverse_and_return(self):
        rows = self.rows.copy()
        for start in (3, 9):
            rows[start:start+3] = reversed(rows[start:start+3])
        self.assertNotEqual(rows[0]["replicate"], rows[3]["replicate"])
        for steps in range(2, 6):
            expected = index(self.rows[:3*steps], steps)
            actual = index(rows[:3*steps], steps)
            self.assertEqual(expected, actual)
            self.assertEqual(actual[2, 1]["payload"], 21)
        self.assertEqual(actual[4, 1]["payload"], 41)

    def test_contrasts(self):
        method = SimpleNamespace(
            m=SimpleNamespace(schedule=lambda profile: self.rows),
            x=SimpleNamespace(CONFIG=["step", "image", "replicate", "run_id"]),
            limits=lambda cal, load: {},
            contrast=lambda a, b, limits: b["payload"]-a["payload"])
        forward = compare(self.rows[:9][::-1], 3, {}, method)
        self.assertEqual(forward, {"guard_forward": [10]*3, "allocator_forward": [10]*3})
        self.assertEqual(compare(self.rows[::-1], 5, {}, method), {
            **forward, "guard_return": [-10]*3, "allocator_return": [-10]*3,
            "eth_h_drift": [20]*3, "r0_drift": [40]*3})

    def test_invalid(self):
        for rows in (self.rows[:-1], self.rows + self.rows[:1],
                     self.rows[:-1] + self.rows[:1]):
            with self.assertRaises(ValueError):
                index(rows, 5)
        for change in (dict(image="R1"), dict(replicate=True), dict(step=0),
                       dict(load="upload"), dict(run_id="r2-1"), dict(phase="AA")):
            with self.subTest(change=change), self.assertRaises(ValueError):
                index([self.rows[0] | change] + self.rows[1:], 5)


if __name__ == "__main__":
    unittest.main()
