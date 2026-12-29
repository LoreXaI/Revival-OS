import copy,json,unittest
import replay
source=json.loads((replay.ROOT/'data.json').read_text())
class Negative(unittest.TestCase):
    def veto(self,change):
        data=copy.deepcopy(source)
        change(data)
        with self.assertRaises((ValueError,AssertionError,KeyError)):
            replay.evaluate(data)
    def test_flag(self):self.veto(lambda d:d['pc']['rows'][-1].__setitem__(6,'0'))
    def test_error(self):self.veto(lambda d:d['ao']['rows'][-1].__setitem__(4,'1'))
    def test_mismatch(self):self.veto(lambda d:d['obj-functional']['evidence'].remove('MISMATCH check 512'))
    def test_abi(self):self.veto(lambda d:d['cache-services'].__setitem__('module',d['o0']['module']))
    def test_missing(self):self.veto(lambda d:d.pop('b1'))
    def test_retry(self):self.veto(lambda d:d['obj-fault0']['evidence'].remove('RETRY-OK'))
    def test_coverage(self):self.veto(lambda d:d['r1']['rows'].pop())
if __name__=='__main__':unittest.main()
