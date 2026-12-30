"""Offline regression for the counter bounds, previous pair and new pair."""
import json
import unittest

import prior
import overlap

class Recovery(unittest.TestCase):
    def test_strict_inner(self):
        def stamp(a,b,w):
            slots=[a,b,22]+[0]*22
            slots[10]=w
            return slots
        s=[stamp(0,5,0),stamp(9,12,8),stamp(14,15,12),stamp(18,19,12),
           stamp(25,27,17),stamp(40,42,18)]
        self.assertEqual(overlap.strict(10,41,s)['rpc_WRITE'],5)
        self.assertEqual(overlap.strict(10,27,s)['rpc_WRITE'],0)
        self.assertIsNone(overlap.strict(13,18,s)['rpc_WRITE'])
        self.assertIsNone(overlap.strict(50,60,s)['rpc_WRITE'])

    def test_aggregate(self):
        windows=prior.summary([1_000_000,2_000_000]*64)
        self.assertEqual(windows['128'],[3.0]*5)
        self.assertEqual(windows['64'],[1.0,2.0,2.0,2.0,2.0])

    def test_changed_input(self):
        with self.assertRaises(ValueError):
            prior.review(b'{}')

class Replay(unittest.TestCase):
    def setUp(self):
        self.raw=json.loads((overlap.HERE/'samples.json').read_text())

    def test_orders(self):
        rows=[r for k in ('up','down') for r in overlap.run(self.raw[k],k)]
        self.assertEqual(len(rows),14)
        for row in rows:
            self.assertLessEqual(row['reader_during_fsync_ms'],row['overlap_ms'])
            self.assertAlmostEqual(row['wr_ms'],row['fsync_ms']+
                            row['write_steps_ms']+row['sampled_proc_ms']+row['fsync_to_sample_ms'])
            lower=row['strict']['rpc_WRITE']
            if lower is not None:
                self.assertLessEqual(lower,row['write_rd_outer'])

    def test_published_concurrency(self):
        for order,raw in self.raw.items():
            for row in overlap.run(raw,order):
                self.assertGreater(row['strict']['rpc_WRITE'],0)
                self.assertGreater(row['strict']['rpc_COMMIT'],0)
                self.assertGreater(row['sync_inside'],0)
                read,write,commit=row['paired_read_write_commit']
                self.assertEqual(read,128 if row['server_KiB']==64 else 64)
                self.assertEqual(write,overlap.PAYLOAD//row['rsize_wsize_B'][1])
                self.assertEqual(commit,8)

    def test_exclusions(self):
        for prefix,change in [('WRITE-OK ','unconfirmed'),('MOUNT ','MOUNT 4096 4096'),
                              ('RESTORED ','missing'),('SYNC ','SYNC 0 0')]:
            data=dict(self.raw['up'])
            data['records']=data['records'][:]
            i=next(i for i,s in enumerate(data['records']) if s.startswith(prefix))
            data['records'][i]=change
            with self.assertRaises(ValueError):
                overlap.run(data,'up')
