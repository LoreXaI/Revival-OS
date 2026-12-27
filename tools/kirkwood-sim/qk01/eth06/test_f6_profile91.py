# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from unittest.mock import patch
from . import f6_profile91 as alt
from .f5_84.freeze import digest, pack


class Binding(unittest.TestCase):
    def test_same_predictions(self):
        old, new = alt.base.freeze(), alt.freeze()
        self.assertEqual(new['validation']['sessions'],old['validation']['sessions'])
        self.assertEqual(old['active'],new['active'])
        self.assertNotEqual(new['validation']['profile_sha256'],old['validation']['profile_sha256'])
        self.assertFalse(alt.binding()['physical_authorization'])

    def test_single_use_and_identity(self):
        seen = dict(parents=['eth06-t0-85-val'],receipts=['c'*64],boots=['d'*64])
        history = pack(seen)
        rows = [dict(id=k,status='complete',values={'irq':1234,'polls':1357},missing_reason={})
                for k in alt.base.ORDER]
        block = dict(parent=alt.base.MOTHER,boot_sha256='a'*64,receipt_sha256='b'*64,cases=rows)
        obs = dict(schema='eth06-t0-observations-v1',freeze_commit='e'*40,sessions=[block])
        witness = dict(boot_sha256='a'*64,receipt_sha256='b'*64,kernel_notes_sha256=alt.NOTES,
                       kernel_sha256=alt.IMAGE,p1_sha256=alt.base.USB,
                       initial=['0/ENODATA']*2,final=['0/ENODATA']*2)
        with patch.object(alt.base,'PREVIOUS',digest(history)), \
             patch.object(alt,'ORIGINAL',digest(pack(alt.base.freeze()))):
            plan = alt.freeze()
            raw = pack(plan)
            obs.update(forecast_sha256=digest(raw),profile_sha256=plan['validation']['profile_sha256'])

            def review(proof, ledger):
                return alt.review(raw,digest(raw),'e'*40,obs,history,ledger,proof)

            self.assertEqual(len(review(witness,seen)['pending']),2)
            for change in (dict(final=['0/ENODATA','0/OK']),dict(kernel_sha256=alt.base.KERNEL)):
                with self.assertRaises(ValueError):
                    review(witness | change,seen)
            with self.assertRaises(ValueError):
                review(witness,seen | dict(parents=seen['parents']+[alt.base.MOTHER]))
