from copy import deepcopy
import unittest

from eth06 import f0, history


def synthetic(delta=300_000_000):
    data = deepcopy(f0.load("aa.json")[:8])
    for row,on in zip(data, f0.protocol()['dashboard_on']):
        row.update(verified=True, session="test", extra_upper_ns=[10**7]*2, dashboard_on=on)
        row['ticks'] = [0,0,100 + (delta//f0.TICK if on else 0),0,0,0,0,0]
        if not on:
            row['dashboard_ns']=[]
    return data


class Design(unittest.TestCase):
    def test_orders(self):
        for d in (-300,0,300):
            result = f0.screen(synthetic(d*10**6))
            self.assertEqual(result['order_sign'], d//300)
            self.assertEqual(result['survives_edge_stress'],bool(d))
            self.assertFalse(result['promotion'])

    def test_guard_band(self):
        self.assertEqual(f0.screen(synthetic(100_000_000))['order_sign'],0)
        self.assertFalse(f0.screen(synthetic(110_000_000))['survives_edge_stress'])
        rows=synthetic()
        rows[1]['ticks'][2]=99
        self.assertEqual(f0.screen(rows)['order_sign'],0)

    def test_pairing(self):
        for key,v in [('session','other'),('verified',False),('dashboard_ns',[]),
                      ('extra_upper_ns',[0,600000001]),('id',synthetic()[0]['id'])]:
            rows=synthetic()
            rows[1][key]=v
            with self.assertRaises(ValueError):
                f0.screen(rows)

    def test_history(self):
        h=history.report()
        self.assertEqual(h['physical']['joins']['tcp'],84)
        self.assertEqual(h['exchange']['projected_already_included'],18)
        self.assertEqual(h['new_holdout_windows'],0)
        self.assertEqual(sum(r['inversions'] for r in h['conditional_mac_controls']
                             if r['metric']=='irq_eth_per_s'),8)
