import copy
import unittest

from aggregation import compare, replay


def fixture():
    frames=[]
    for i in range(9):
        # Four 64 KiB reads merged into one per leg every second.
        stat=[i,3*i,512*i,200*i,0,0,0,0,0,200*i,200*i]+[0]*6
        frames.append(dict(t=i,end=i+.01,done_KiB=i*256,irq=2*i,stat=[stat,stat[:]]))
    return dict(variant='C4',frames=frames)


class AggregationTest(unittest.TestCase):
    def test_scaling(self):
        x=replay(fixture())
        t=x['total']
        self.assertEqual(t['reads_s'],2)
        self.assertEqual(t['irq_s'],2)
        self.assertEqual(t['irq_MiB'],8)
        self.assertEqual(t['reads_MiB'],8)
        self.assertEqual(t['ops_plus_merges_MiB'],32)
        self.assertEqual(t['mean_KiB'],256)
        self.assertEqual(t['members'][1]['mean_depth'],.2)
        self.assertEqual(t['members'][1]['residue_sectors'],0)

    def test_overlap(self):
        a=fixture()
        b=copy.deepcopy(a)
        b['variant']='REF'
        for frame in b['frames']:
            frame['done_KiB']+=1856
        r=compare([a,b])['regions']['C4-REF']
        self.assertEqual(r['common_MiB'],.1875)
        self.assertEqual(r['matched_edges_KiB'],[])
        with self.assertRaises(ValueError):
            compare([a,a])

    def test_counter(self):
        for i in (0,1,2,4,10,15):
            rows=fixture()
            rows['frames'][4]['stat'][0][i]+=1000
            with self.subTest(field=i), self.assertRaises(ValueError):
                replay(rows)
        rows=fixture()
        rows['frames'][4]['stat'][0][8]=1
        self.assertEqual(replay(rows)['inflight'][0][4],1)

    def test_ambiguity(self):
        # Same completed reads, sectors and merges without edge effects.
        def counts(sizes):
            return len(sizes),128*sum(sizes),sum(s-1 for s in sizes)
        self.assertEqual(counts([4,4]),counts([3,5]))


class WitnessTest(unittest.TestCase):
    def test_histograms(self):
        from quartets import pair, member
        self.assertEqual(pair(4,16),([0,2,0,2],[0,0,4,0]))
        self.assertEqual(pair(3,10),([1,1,0,1],[0,2,1,0]))
        with self.assertRaises(ValueError):
            pair(1,4)
        sample=[dict(reads=4,merges=k,sectors=2048) for k in (10,15)]
        self.assertEqual(member(sample)['boundary_credit'],[2,0,3])


class ArchiveTest(unittest.TestCase):
    def test_setup(self):
        from setup_io import report
        data=report()
        self.assertFalse(data['timing_eligible'])
        self.assertEqual(data['nested_solo']['reads'],13921)
        for tag in ('04','05'):
            outer=data['setup_'+tag]
            core=data['without_last_interval']
            self.assertLess(outer['range_KiB'][0],core['range_KiB'][0])
            self.assertGreater(outer['range_KiB'][1],core['range_KiB'][1])
            self.assertLess(outer['reads'],core['reads'])
            self.assertLess(outer['irq'],core['irq'])


class RegionTest(unittest.TestCase):
    def test_interior(self):
        from regions import regions
        a=fixture()
        b=copy.deepcopy(a)
        b['variant']='LDMIA'
        for frame in b['frames']:
            frame['done_KiB']+=512
        r=regions([a,b])['C4-LDMIA']
        self.assertEqual(r['identical_ranges']['LDMIA']['range_KiB'],[512,2048])
        for frame in b['frames']:
            frame['done_KiB']+=64
        r=regions([a,b])['C4-LDMIA']
        self.assertEqual(r['identical_ranges'],{})
        self.assertEqual(r['within_common']['C4']['range_KiB'],[768,2048])
        self.assertEqual(r['within_common']['LDMIA']['range_KiB'],[576,1856])
