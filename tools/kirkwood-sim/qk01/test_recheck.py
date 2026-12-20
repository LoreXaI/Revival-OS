"""Small host checks of QK's guest rTorrent log reduction."""
import unittest

from guest import recheck


class Recheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        digest, cls.pieces, cls.torrent = recheck.fixture()
        cls.info = dict(sha256=digest)
        cls.logs = "QKRT_STOP 245\n" + "".join(
            f"H index:{i} {h.hex()}.\nA index:{i}.\n" for i, h in enumerate(cls.pieces))

    def test_partial_progress_is_not_the_final_count(self):
        self.assertEqual(len(self.pieces), 385)
        self.assertNotEqual(self.pieces[-1], self.pieces[0])
        self.assertIn(b"".join(self.pieces), self.torrent)
        obs = recheck.verify(self.info, self.pieces, 5, self.logs)
        self.assertEqual((obs["accepted_total"], obs["hash_count"], obs["progress"]), (385, 385, 240))

    def test_reject_duplicate_and_missing_index(self):
        for log in (self.logs.replace("A index:4.", "A index:5."),
                    self.logs.replace("H index:4 ", "H index:5 "),
                    self.logs + "H bad\n", self.logs + "QKRT_STOP 245\n"):
            with self.assertRaises(ValueError):
                recheck.verify(self.info, self.pieces, 5, log)

    def test_reject_modified_tail(self):
        bad = self.logs.replace(self.pieces[-1].hex(), self.pieces[0].hex())
        with self.assertRaises(ValueError):
            recheck.verify(self.info, self.pieces, 5, bad)

    def test_reject_absent_progress(self):
        for count in (0, 245, 246):
            with self.assertRaises(ValueError):
                recheck.verify(self.info, self.pieces, count, self.logs)


if __name__ == "__main__":
    unittest.main()
