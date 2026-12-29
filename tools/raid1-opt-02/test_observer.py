"""Synthetic timing and exclusion checks, without the private archive."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import observer


def sample(i, send, irq):
    row = dict(sample=i, host_send_ns=send, host_reply_ns=send+3,
               guard_identity=[100, 2], nas_uptime_cs=i*20, irq=irq,
               unhandled=0, unhandled_state='unchanged', count=0,
               count_decreased=False, last_changed=False, last_unhandled_ms=0)
    if i > 1:
        row.update(irq_delta=10, elapsed_cs=20)
    return row


def inputs():
    items = [sample(i, t, i*10) for i,t in enumerate((5, 9, 15, 20, 28, 35), 1)]
    health = sample(1, 21, None)
    health.update(attributes_s=[0, 0], observed_s=2, published_s=1,
                  smart=[dict(age_s=2, health='good', firmware='passed')]*2)
    events = dict(irq=dict(rc=255, samples=items), health=dict(rc=255, samples=[health]))
    transport = dict(status='interrupted', timing_eligible=False, fit_allowed=False,
                     events=events)
    pair = {}
    for side, port in [('nas', 10), ('pc', 20)]:
        pair[side] = dict(marker='first', system=dict(send_ns=3, reply_ns=7),
                          worker=dict(pid=20, start=5, user=2, system=3),
                          tcp=dict(inode=4, local_port=port, peer_port=30-port,
                                   total_retrans=int(side == 'pc'), total_rto=0,
                                   bytes_retrans=0, dsack_dups=0, data_segs_out=1,
                                   bytes_sent=16))
    return {'transport':transport, 'endpoint-pair':dict(rows=[pair]),
            'census':[dict(pid=20, start=5, socket_inode=4)]}


def inspect(data):
    with TemporaryDirectory() as d:
        for name, value in data.items():
            (Path(d)/(name+'.json')).write_text(json.dumps(value))
        return observer.observe(Path(d), 10, 30)


class ObserverTests(unittest.TestCase):
    def test_straddling_samples(self):
        report = inspect(inputs())
        self.assertEqual(report['eth_bounds']['get_delta_range'], [10, 50])
        self.assertEqual(report['eth_bounds']['inner']['samples'], [3, 4])
        self.assertEqual(report['eth_bounds']['outer']['samples'], [1, 6])
        self.assertEqual(report['irq']['phases']['boundary']['n'], 2)
        self.assertEqual(report['irq']['samples'][2]['since_previous']['phase'], 'boundary')
        self.assertEqual(report['irq']['samples'][3]['since_previous']['phase'], 'inside')
        self.assertEqual(report['health']['samples'][0]['publication_age_s'], 1)
        self.assertEqual(report['initial_only']['pc']['tcp']['total_retrans'], 1)
        self.assertNotIn('guard_identity', json.dumps(report))
        self.assertNotIn('inode', json.dumps(report))

    def test_touching_edges(self):
        for a,b in [(6,10), (10,12), (25,30), (30,32)]:
            self.assertEqual(observer.phase(a,b,10,30), 'boundary')

    def test_no_outer_bound(self):
        data = inputs()
        data['transport']['events']['irq']['samples'].pop()
        with self.assertRaisesRegex(ValueError, 'unbracketed'):
            inspect(data)

    def test_discontinuous_irq(self):
        for key, invalid in [('sample', 9), ('host_send_ns', 3), ('irq', 1),
                             ('guard_identity', [100, 7]), ('irq_delta', 4),
                             ('elapsed_cs', 99)]:
            with self.subTest(key=key):
                data = inputs()
                data['transport']['events']['irq']['samples'][2][key] = invalid
                with self.assertRaises(ValueError):
                    inspect(data)

    def test_changed_worker(self):
        data = inputs()
        data['census'][0]['start'] += 1
        with self.assertRaisesRegex(ValueError, 'worker'):
            inspect(data)

    def test_wrong_window(self):
        data = inputs()
        data['transport']['timing_eligible'] = True
        with self.assertRaisesRegex(ValueError, 'excluded'):
            inspect(data)

    def test_wrong_health_age(self):
        data = inputs()
        data['transport']['events']['health']['samples'][0]['observed_s'] += 1
        with self.assertRaisesRegex(ValueError, 'age'):
            inspect(data)

    def test_endpoint_after_start(self):
        data = inputs()
        data['endpoint-pair']['rows'][0]['nas']['system']['reply_ns'] = 12
        with self.assertRaisesRegex(ValueError, 'pre-GET'):
            inspect(data)


if __name__ == '__main__':
    unittest.main()
