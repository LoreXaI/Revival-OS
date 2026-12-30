"""Mutation checks on private copies held only in process memory."""
import json
import unittest
from reduce import HERE, G2, analyse, read, replay

class Replay(unittest.TestCase):
    def setUp(self):
        self.raw = read(G2,'fault0/console')
        self.ev = json.loads(read(HERE,'evidence.json'))
        self.layout = json.loads(read(HERE,'layout.json'))

    def test_exact(self):
        actual = replay()
        self.assertEqual(actual,json.loads((HERE/'result.json').read_text()))
        self.assertIsNone(actual['addresses']['dma_mapping_of_r0'])
        self.assertIsNone(actual['console']['call_trace'])
        self.assertIsNone(actual['md']['sync_completed'])

    def test_registers(self):
        for old,new in ((b'00a30400',b'00a30404'),(b'd084bba9',b'd084bbaa'),
                        (b'c0347180',b'c0347184'),(b'd0846068',b'd0846064')):
            with self.subTest(old=old), self.assertRaises(ValueError):
                analyse(self.raw.replace(old,new),self.ev,self.layout)

    def test_abi(self):
        self.layout['layout_bytes']['tcb.starget'] -= 4
        with self.assertRaisesRegex(ValueError,'TCB'):
            analyse(self.raw,self.ev,self.layout)

    def test_assembly(self):
        self.ev['arm'] = [s.replace('ebfff539','ebfff538') for s in self.ev['arm']]
        with self.assertRaisesRegex(ValueError,'PC/LR'):
            analyse(self.raw,self.ev,self.layout)

    def test_stage(self):
        with self.assertRaises(ValueError):
            analyse(self.raw.replace(b'RECOVER-READ',b'RECOVER-SKIP'),self.ev,self.layout)

if __name__ == '__main__':
    unittest.main()
