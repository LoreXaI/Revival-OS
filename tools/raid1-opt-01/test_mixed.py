"""Small tests of the mixed-window arithmetic without any acquisition."""
import unittest

from mixed import reduce, service


def example():
    s = dict(elapsed_ns=5_000_000_000, delivered_ns=[100_000_000*i for i in range(1,50)],
             worker_ticks=[100, 145])
    edges = {}
    for name, t in zip(('before','client-before','client-after','after'), (-3,-1,6,9)):
        i = t+4
        edges[name] = dict(uptime=i,uptime_end=i+.125,done_kib=i*20480,
            pc_from_get_ns=[t*10**9,t*10**9+125_000_000],
            cpu=[50*i,0,45*i,i,4*i,0,0,0],irq={'storage':10*i},
            members=[[10*i,0,40960*i,500*i,0,0,0,0,0,0,500*i] for _ in range(2)])
    return dict(sample=s,edges=edges)


class Timing(unittest.TestCase):
    def test_bounds(self):
        r = reduce(example())
        self.assertEqual(r['upper_md_during_get_MiB_s'],28)
        a = r['intervals']['enclosing']
        self.assertEqual(a['span_s'], [6.865,7.135])
        self.assertEqual(a['busy_pct'],95)
        self.assertEqual(a['iowait_pct'],4)
        self.assertEqual(r['application']['internal']['n'],48)

    def test_peaks(self):
        s = example()['sample']
        s['delivered_ns'] = [x+200_000_000*((i+2)//8) for i,x in enumerate(s['delivered_ns'])]
        s['elapsed_ns'] = s['delivered_ns'][-1]+1
        p = service(s)['peaks']['200']
        self.assertEqual(p['read_numbers'],[7,15,23,31,39,47])
        self.assertEqual(p['near_second'],5)
        self.assertEqual(p['eight_reads'],5)

    def test_reject(self):
        for k,bad in [('pc_from_get_ns',[-10,1]),('uptime_end',10.1),('done_kib',999999)]:
            data = example()
            data['edges']['client-before'][k] = bad
            with self.assertRaises(ValueError):
                reduce(data)

    def test_partial(self):
        s = example()['sample']
        s['delivered_ns'].pop()
        with self.assertRaises(ValueError):
            service(s)


class Archive(unittest.TestCase):
    def test_ctrl_and_mirror(self):
        from tempfile import TemporaryDirectory
        from custody import Path, SEQUENCE, timeline
        with TemporaryDirectory() as d:
            base = Path(d)
            remote = [f'{tag} {t}' for tag,t in zip(SEQUENCE,[0,1,3000,40000,80000,80001,86000,86000])]
            remote[-1] += ' cancelled_verified'
            def write_events(rows):
                (base/'events').write_text(''.join(f'{r}\n' for r in rows))
            def write_mirror(rows):
                (base/'events.pc').write_text(''.join(f'{i} {r}\n' for i,r in enumerate(rows)))
            write_events(remote)
            write_mirror(remote)
            self.assertEqual(timeline(base)['STOP'],80000)
            write_events(remote[:-1])
            with self.assertRaises(ValueError):
                timeline(base)
            write_mirror(remote[:-1])
            with self.assertRaises(ValueError):
                timeline(base)

    def test_manifest(self):
        from tempfile import TemporaryDirectory
        from custody import Path, sha256, verify, json
        with TemporaryDirectory() as d:
            base = Path(d)
            proof = base/'result.json'
            proof.write_text('{}')
            raw = json.dumps({proof.name:sha256(proof.read_bytes()).hexdigest()}).encode()
            (base/'manifest.json').write_bytes(raw)
            pin = sha256(raw).hexdigest()
            self.assertEqual(verify(base,pin),1)
            proof.write_text('[]')
            with self.assertRaises(ValueError):
                verify(base,pin)
