# SPDX-License-Identifier: GPL-3.0-or-later
"""Mutually exclusive hardware binding for the existing one-shot validation."""
import json
from . import f6_freeze89 as base
from .f5_84.freeze import digest, pack
from .f5_84.validation import score, validate_plan
from .sustained import require

ORIGINAL = '2a50598e3ff67b325ad51f8a17fdb69e63d8371a32cac461363fd2cd5ed060c3'
IMAGE = '5f8fdd38e90bceabef392ab0d5f8c3cb7db45f710b86ddd56879ed3e53563d0f'
NOTES = '85c8771ac0fdc1ceafe49a67d7b0e2f9313a30235ff806c3f83c1a2f5dac6247'


def freeze():
    plan = base.freeze()
    require(digest(pack(plan)) == ORIGINAL, '89 changed')
    plan['profile'].update(kernel_sha256=IMAGE, kernel_notes_sha256=NOTES,
                           cache91='both ports OFF, never armed before sealing validation')
    plan['validation']['profile_sha256'] = digest(pack(plan['profile']))
    validate_plan(plan['validation'])
    plan.update(schema='eth06-f6-91-r4-v1', alternative_to=ORIGINAL)
    return plan


def binding():
    plan = freeze()
    return dict(schema=plan['schema'], alternative_to=ORIGINAL, active=plan['active'],
                forecast_sha256=digest(pack(plan)), profile_sha256=plan['validation']['profile_sha256'],
                profile=plan['profile'], history_sha256=base.PREVIOUS,
                sessions_sha256=digest(pack(plan['validation']['sessions'])),
                exclusive=True, physical_authorization=False, fit_allowed=False)


def review(raw, pin, commit, observations, history, seen, witness):
    require(digest(raw)==pin and raw==pack(freeze()), 'wrong variant')
    require(digest(history)==base.PREVIOUS,'history changed')
    for key,ids in json.loads(history).items():
        require(set(ids)<=set(seen[key]), 'missing history')
    require([s['parent'] for s in observations['sessions']]==[base.MOTHER], 'validation only')
    block = observations['sessions'][0]
    require([row['id'] for row in block['cases']]==base.ORDER, 'case order')
    # B supplies the independently sealed, boot-bound evidence. ENODATA
    # before/after distinguishes never armed from a previously stopped bank.
    expected = dict(boot_sha256=block['boot_sha256'], receipt_sha256=block['receipt_sha256'],
                    kernel_notes_sha256=NOTES, kernel_sha256=IMAGE, p1_sha256=base.USB,
                    initial=['0/ENODATA']*2, final=['0/ENODATA']*2)
    require(witness==expected, 'wrong identity or cache armed')
    return score(json.loads(raw)['validation'], observations, forecast_sha256=pin,
                 freeze_commit=commit, seen=seen)


if __name__ == '__main__':
    print(pack(binding()).decode('ascii'), end='')
