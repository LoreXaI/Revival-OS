import unittest

from .receipt import HEADER, RECORD, U32, reduce


class TestProfile(unittest.TestCase):
    def make(self,mode=4,mask=1,reason=1,lost=0,cause=4,command=U32):
        h=HEADER.pack(0x31305950,2,mask,mode,1,1,lost,reason,1,1000001,80,5)
        return h+RECORD.pack(2,1,1,7,1,1,cause,0x80006,0,1,command,0,0,0,0,0)

    def verify(self,b,mode=4,mask=1):
        return reduce(b,mode,mask,1,1,lambda *a:None)

    def test_sentinel(self):
        for cause in (4,6):
            self.assertEqual(self.verify(self.make(cause=cause))['counters']['skipped'],1)
        for cause in (0x80004,2,0):
            with self.assertRaises(ValueError):
                self.verify(self.make(cause=cause))
        with self.assertRaises(ValueError):
            self.verify(self.make(command=0))
        self.assertEqual(self.verify(self.make(cause=0x80004,command=0))['counters']['end'],1)

    def test_reference(self):
        self.assertEqual(self.verify(self.make(mode=8,command=0),8)['counters']['command_reads'],1)
        with self.assertRaises(ValueError):
            self.verify(self.make(mode=8),8)
        with self.assertRaises(ValueError):
            self.verify(self.make(),8)

    def test_incomplete(self):
        for raw in (self.make(reason=2),self.make(lost=1),self.make()[:-1],self.make()+b'x'):
            with self.assertRaises(ValueError):
                self.verify(raw)

    def test_reserved(self):
        for mode,mask in ((3,1),(12,1),(4,513),(4,963),(4,0)):
            with self.assertRaises(ValueError):
                self.verify(self.make(mode,mask),mode,mask)
