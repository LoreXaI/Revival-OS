"""Small public fixtures for the capture contract, independent of lab archives."""
import struct
import unittest

from reduce import decode, md, rearm, rings


def raw(*, clock=15, event=1, group=1, lost=0, stop=1, last=0):
    return struct.pack('<8I4Q', 0x31305950, 1, 1, 0, 1, 1, lost, stop,
                       10, 30, 30 if stop==2 else 20, 1) + struct.pack(
        '<QIHH12I', clock, 7, group, event, 2, 0, 9, 1448, *([0]*7), last)


def row(ns, tag, **fields):
    return ns, 42, tag, fields


class TestReduction(unittest.TestCase):
    def test_wire(self):
        meta, rows = decode(raw(), 1, 0)
        self.assertEqual(meta['counts'], {'tx_attempt': 1})
        self.assertEqual(rows[0][3]['bytes'], 1448)
        for data in (raw()[:-1], raw()+b'!', raw(group=2), raw(event=16), raw(last=1),
                     raw(lost=1), raw(stop=2), raw(clock=9), raw(clock=21)):
            with self.assertRaises(ValueError):
                decode(data, 1, 0)
        self.assertEqual(decode(raw(lost=1),1,0,partial=True)[0]['lost'], 1)

    def test_scope(self):
        header = struct.pack('<8I4Q', 0x31305950,1,8,445,10,1,0,1,10,30,20,1)
        for ports in (445,445<<16):
            data = header+struct.pack('<QIHH12I',11,0,4,1,0,0,ports,*([0]*9))
            decode(data,8,445)
            with self.assertRaises(ValueError):
                decode(data,8,446)
            with self.assertRaises(ValueError):
                decode(header+data[64:88]+bytes(40),8,445)

    def test_both_ports(self):
        start = [row(t,'napi_request', ifindex=t) for t in (2,3)]
        denied = row(4,'napi_result', ifindex=2, granted=0, mask_written=0)
        self.assertEqual(rearm(start+[denied]), dict(denied=1,right_open=1))
        denied[3]['mask_written'] = 1
        with self.assertRaises(ValueError):
            rearm(start+[denied])

    def test_ring_wrap(self):
        key = dict(ifindex=2, queue=0, ordinal=0xffffffff)
        publish = row(1,'tx_ring',**key, first_slot=7, occupied=3, descriptors=2, ring_size=8)
        status = row(2,'tx_status',**key, slot=7, force=0, cmd_sts=0)
        done = row(3,'tx_reclaimed',**key,slot=7)
        self.assertEqual(rings([publish,status,done])['right_open'],1)
        for data in ([publish,done],[publish,publish]):
            with self.assertRaises(ValueError):
                rings(data)
        status[3]['cmd_sts'] = 1<<31
        with self.assertRaises(ValueError):
            rings([publish,status,done])

    def test_md_tick_wrap(self):
        begin = row(1,'md_begin',minor=0,hz=100,max_hi=1,max_lo=2,start_hi=0,start_lo=0,
                    window=256,depth=512)
        speed = row(2,'md_speed',minor=0,jiffies=0,mark=2**32-100,done_lo=400,
                    mark_cnt_lo=0,currspeed=101,speed_min=1,speed_max_checked=100)
        result = md([begin,speed])
        self.assertEqual(result['over_limit'],1)
        self.assertEqual(result['arrays'][0]['max_sectors'],2**32+2)
        speed[3]['currspeed'] -= 1
        with self.assertRaises(ValueError):
            md([begin,speed])


if __name__ == '__main__':
    unittest.main()
