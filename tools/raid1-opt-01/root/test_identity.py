"""Synthetic receipts only. None of these are admission evidence."""
import unittest
from identity import NOTES, expected, verify


class Identity(unittest.TestCase):
    def test_binding(self):
        for tag in NOTES:
            proof = dict(expected(tag), previous_boot="a"*64, current_boot="b"*64)
            verify(tag, proof)
            for other in set(NOTES)-{tag}:
                for key in ("p1","raid1_file","raid1_note"):
                    with self.assertRaises(ValueError):
                        verify(tag, dict(proof, **{key: expected(other)[key]}))
            for key in proof:
                with self.assertRaises(ValueError):
                    verify(tag, {k:v for k,v in proof.items() if k != key})
            for bad in (dict(initstate="coming"), dict(registered=1), dict(root_ro=False),
                        dict(current_boot=proof["previous_boot"]), dict(md_mod_note="f"*64)):
                with self.assertRaises(ValueError):
                    verify(tag, dict(proof, **bad))
