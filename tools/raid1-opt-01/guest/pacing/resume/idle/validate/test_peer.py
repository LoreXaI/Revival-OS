import unittest
from review import actions

class Drenaggi(unittest.TestCase):
    def test_third(self):
        def cut(t,first,before,after):
            return [t,t+1,t+2,t+3,1,first,before,after,0,1]
        m=actions([cut(1,2,0,1),cut(5,1,1,1),cut(10,0,1,1)])
        self.assertEqual(m["first"],[1,1,1,0])
        self.assertEqual(m["delivery_by_first"],[0,0,1,0])
        self.assertEqual((m["no_delivery_between"],m["longest"]),(1,2))

    def test_empty(self):
        self.assertEqual(actions([]),dict(drains=0))

if __name__=="__main__":
    unittest.main()
