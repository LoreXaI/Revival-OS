import json
from pathlib import Path
from unittest import TestCase
from . import control, continuity, freeze
from .engine import Engine
from .model import Case, simulate, MIB

class TestCalendar(TestCase):
    def test_forecast_contract(self):
        for name, module in [('guest',control),('continuity',continuity),('smb',freeze)]:
            data = (Path(__file__).parent/(name+'-freeze.json')).read_bytes()
            self.assertEqual(data, (json.dumps(module.forecast(), sort_keys=True, indent=2)+'\n').encode())

    def test_nonblocking_device_and_nested_preemption(self):
        e = Engine()
        e.launch('A', iter([('task',30)]), e.stop)
        e.launch('B', iter([('dma',10), ('napi',10)]), lambda:None)
        e.later(15,'irq',lambda:e.launch('C',iter([('irq',4)]),lambda:None))
        self.assertEqual(sum(e.run().values()),44)
        self.assertEqual(e.wait['A','task'],14)
        self.assertEqual(e.wait['B','napi'],4)

    def test_standby(self):
        a = simulate(Case(mib=1),True)
        b = simulate(Case(mib=1,disk='ram-raid1-check',wake_us=1000000),True)
        self.assertEqual(b['primary'], a['primary'])
        self.assertEqual(b['md']['bytes'],0)
        self.assertGreater(simulate(Case(mib=1,disk='raid1',wake_us=1000000))['duration_us'],1000000)
        self.assertEqual(simulate(Case('tx',mib=1,disk='raid1',wake_us=1000000))['primary'],
                         simulate(Case('tx',mib=1))['primary'])

    def test_caps_and_accounting(self):
        for s, n in [('smb8',7),('smb1',49)]:
            r=simulate(Case(s,rival='rx',rate=2,disk='raid1-check'),True)
            self.assertEqual(r['primary']['deliveries'],n)
            self.assertEqual(r['primary']['bytes'],49*MIB)
            self.assertGreater(r['md']['bytes'],0)
            self.assertLessEqual(abs(r['rival']['MiB_s']-2),.02)
            self.assertEqual(r['cpu_us'],sum(r['actor_us'].values()))
            self.assertEqual(r['duration_us'],sum(r['context_us'].values()))

    def test_serial_and_shared(self):
        pair=simulate(Case('rx',2,'rx'),True)
        serial=simulate(Case('rx',2,'rx',serial_rx=True),True)
        self.assertGreater(pair['switches'],1)
        self.assertEqual(serial['rival']['bytes'],0)
        self.assertEqual(serial['rival']['tail_unfinished_us'],serial['duration_us'])

    def test_equal_average(self):
        a,b=map(continuity.pattern,(False,True))
        self.assertEqual(a['duration_us'],b['duration_us'])
        self.assertEqual([a['pauses_ge300ms'],b['pauses_ge300ms']],[0,4])

    def test_bad_input(self):
        for kw in [dict(primary='bad'),dict(mib=0),dict(quantum_us=0),dict(rate=2),dict(serial_rx=True)]:
            with self.assertRaises(ValueError):
                simulate(Case(**kw))
        with self.assertRaises(RuntimeError):
            Engine().run(1000)
