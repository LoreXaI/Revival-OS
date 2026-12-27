# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind a distinct prospective comparison after a pre-load veto. No live interfaces."""
from hashlib import sha256
import json
import re

from . import score95, supplement95 as s


def pack(record):
    return (json.dumps(record, sort_keys=True, indent=2, allow_nan=False)+'\n').encode()


def digest(raw):
    return sha256(raw).hexdigest()


def identity(raw):
    """Check correspondence. The laboratory authenticates the full boot94 receipts."""
    frame = json.loads(raw)
    s.require(frame['result'] == 'verified' and frame['rc'] == 0 and frame['stderr'] == '',
              'boot verdict')
    output = frame['stdout']
    identities = re.findall(r'(?m)^identity boot_sha256=([a-f0-9]{64}) p1_sha256=([a-f0-9]{64})$', output)
    finals = re.findall(r'(?m)^BOOT91_R4_VERIFIED boot_sha256=([a-f0-9]{64}) kernel_notes=([a-f0-9]{64}) ', output)
    s.require(len(identities) == len(finals) == 1 and identities[0][0] == finals[0][0],
              'boot identity')
    return (*identities[0], finals[0][1], frame['script_sha256'])


def transfer(raw, pin, old, new, veto_pin):
    """Original plan and all numerical values must survive byte for byte.

    The caller first checks the entire veto archive and proves zero exposure.
    Commit the transfer digest before allowing any observations on the new boot.
    """
    doc = score95.unpack(raw, pin)
    s.require(doc['boot_proof_sha256'] == digest(old) and pack(doc) == raw, 'original')
    previous, *old_build = identity(old)
    current, *new_build = identity(new)
    s.require(previous != current and old_build == new_build, 'unmatched build or boot')
    s.require(re.fullmatch('[a-f0-9]{64}', veto_pin), 'prior veto')
    revised = dict(doc, origin='simulated prospective 91 R4/P4, transferred unchanged to another boot',
                   boot_proof_sha256=digest(new), original_forecast_sha256=pin,
                   original_boot_proof_sha256=digest(old), pre_load_veto_sha256=veto_pin)
    return pack(revised)


def compare(raw, pin, old, new, veto_pin, commitment, receipts):
    translated = transfer(raw, pin, old, new, veto_pin)
    result = score95.score(translated, commitment, new, receipts)
    return dict(result, scope='transfer', original_forecast_sha256=pin,
                transferred_forecast_sha256=commitment)
