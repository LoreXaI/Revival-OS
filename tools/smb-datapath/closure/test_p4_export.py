# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic cross-checks, no network."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import p4_export as p


class TestTwoClients(unittest.TestCase):
    def test_pending_and_race(self):
        events = [dict(ns=1,event="start",version="1.17.0"),
                  dict(ns=2,event="profile",compatible=True,cipher_id=1,dialect=785,
                       signing_algorithm_id=1,encrypted=True,client_requires_signing=True,
                       server_requires_signing=True,read_max_bytes=122880),
                  dict(ns=3,event="submit",offset=0,length=122880),
                  dict(ns=4,event="recv",offset=0,length=122880),
                  dict(ns=5,event="submit",offset=122880,length=122880)]
        out = p.python_events(events,122880,122881,True)
        self.assertEqual((out["bytes"],out["pending"],out["verified"]),(122880,122880,False))
        events.append(dict(ns=6,event="recv",offset=122880,length=1))
        with self.assertRaises(ValueError):
            p.python_events(events,122880,122881,True)
        events.append(dict(ns=7,event="complete",size=122881,verified=True))
        out = p.python_events(events,122880,122881,False)
        self.assertEqual(out["replies"],{"122880":1,"1":1})
        self.assertTrue(out["verified"])

    def test_samba(self):
        def event(kind,offset,size,t):
            return dict(event=kind,offset=offset,length=size,result=size,seq=t%2+1,status=0,
                        max_read=8388608,cipher_id=1,file_bytes=offset+size,end_ns=t)
        records = [event("begin",0,10,0),event("submit",0,6,1),event("submit",6,4,2),
                   event("recv",6,4,4),event("recv",0,6,5),event("sink",0,6,6),event("sink",6,4,7),
                   event("end",0,0,8)]
        sa,sink = p.samba_events(records,8388608,10)
        self.assertEqual(sa["bytes"],10)
        self.assertEqual(sink,[(6,6),(7,10)])
        partial = [records[i] for i in (0,1,2,4,5)]
        second,_ = p.samba_events(partial,8388608,10,cut_seq=1)
        self.assertEqual((second["pending"],second["bytes"],second["pending_submit_ns"]),(1,6,2))
        with self.assertRaises(ValueError):
            p.samba_events(partial,8388608,10,cut_seq=2)
        with self.assertRaises(ValueError):
            p.samba_events(records,122880,10)

    def test_stop(self):
        with TemporaryDirectory() as tmp:
            attempt = dict(status="interrupted",start_ns=1,end_ns=2,episodes=[],
                           exception="TimeoutError",stage="both")
            row, = p.collect(Path(tmp),"closure-p4-o","O",attempt)
            self.assertEqual(row["status"],"interrupted")
            self.assertIsNone(row["smb_bytes"])


if __name__ == "__main__":
    unittest.main()
