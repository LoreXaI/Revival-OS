"""Refuse stale boots, swapped modules and false terminal states."""
from copy import deepcopy
import unittest
from identity import expected
from transition import validate


def boot(tag,mark):
    ref = expected(tag)
    return dict(identity=dict(p1_sha256=ref['p1'],kernel_notes_sha256=ref['kernel_notes'],
                boot_id_sha256=mark*64,fdt_sha256='e'*64,gpt_sha256='b'*64),
                protection=dict(boot_id_sha256=mark*64,current=True,mode='normal',thermal_sensor='ok',
                                overflow=False,pending=False,expired=False),
                live_notes={'md-mod':ref['md_mod_note'],'raid1':ref['raid1_note']},
                phase='installed',writer_phase='trial',p2_mounted=True,torrent='running')


class Transition(unittest.TestCase):
    def test_routes(self):
        for edge in ('REF-C4','C4-REF','C4-LDMIA','LDMIA-REF'):
            x,y = edge.split('-')
            old,new = boot(x,'a'),boot(y,'c')
            validate(edge,old,new)
            with self.assertRaises(ValueError):
                validate(edge,old,boot(y,'a'))
            for field in ('live_notes','identity'):
                with self.assertRaises(ValueError):
                    validate(edge,old,dict(new,**{field:old[field]}))
            for field,key,value in [('identity','gpt_sha256','f'*64),('live_notes','md-mod','e'*64),
                                    ('protection','pending',True),('protection','current',False),
                                    ('protection','thermal_sensor','unknown')]:
                bad=deepcopy(new)
                bad[field][key]=value
                with self.assertRaises(ValueError):
                    validate(edge,old,bad)
            with self.assertRaises(ValueError):
                validate(edge,old,dict(new,phase='trial'))
