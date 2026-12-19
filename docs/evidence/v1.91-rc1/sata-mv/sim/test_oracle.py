"""Verifiche della matrice sintetica e, con TREE_R4, degli estratti Linux."""
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

import oracle

EXPECTED = json.loads((oracle.HERE / 'oracle.json').read_text())


class Oracle(unittest.TestCase):
    def test_hash_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            tree = Path(tmp)
            driver = tree / oracle.DRIVER
            driver.parent.mkdir(parents=True)
            driver.write_text("sorgente differente")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                oracle.extract(tree, tree)
            self.assertFalse((tree / "driver.h").exists())

    def test_cases(self):
        digest = hashlib.sha256()
        steps = arrivals = 0
        for cmd, state in oracle.replay(oracle.cases()):
            digest.update(cmd.encode())
            steps += 1
            if cmd.startswith('Q ') and not cmd.endswith(' 0\n'):
                arrivals += 1
                inject = int(cmd.split()[-1])
                # Stessa porta, indice già letto, oppure altra porta priva di DONE nello snapshot.
                self.assertEqual(state['0.rsp_out'], 2 if inject <= 2 else 1)
                self.assertEqual(state['1.rsp_out'], 0)
                self.assertEqual(state['0.active'] | state['1.active'], 0 if inject <= 2 else 128)
        self.assertEqual(arrivals, 12)
        self.assertEqual(steps, EXPECTED['steps'])
        self.assertEqual(digest.hexdigest(), EXPECTED['input_sha256'])

    def test_compare_rejects_partial_or_wrong_trace(self):
        rows = list(oracle.replay([('N', 2, 0, 0)]))
        with self.assertRaises(ValueError):
            oracle.compare(rows, "")
        with self.assertRaisesRegex(ValueError, "sw_mask"):
            oracle.compare(rows, ' '.join('0' for _ in rows[0][1]))

    @unittest.skipUnless(os.environ.get("TREE_R4"), "opzionale, richiede TREE_R4 e cc")
    def test_native_trace(self):
        self.assertEqual(oracle.run(Path(os.environ["TREE_R4"])), EXPECTED)


if __name__ == "__main__":
    unittest.main()
