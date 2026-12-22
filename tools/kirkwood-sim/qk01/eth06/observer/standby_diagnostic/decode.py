# SPDX-License-Identifier: GPL-3.0-or-later
"""Decode private SD1 refusals offline. Never supply an admission decision."""
import re

PLAIN = frozenset("""
CLOCK_BACK GATE_CLOCK GATE_CLOSE GATE_DEVICE GATE_FIELDS GATE_FSTAT GATE_FUTURE
GATE_HOLD GATE_INODE GATE_LINE GATE_LOOKUP GATE_OPEN GATE_SHUTDOWN GATE_STALE
GATE_TIME GATE_VERSION GATE_WIDTH ID0_ZERO ID1_ZERO INPUT_BACK INPUT_CLOSE
INPUT_DEVICE INPUT_DIR INPUT_DIR_CLOSE INPUT_FSTAT INPUT_FUTURE INPUT_INODE
INPUT_LINE INPUT_LOOKUP INPUT_OPEN INPUT_STALE INPUT_TIME LAYOUT_HOLD
LAYOUT_PENDING MAINTENANCE MD_ACTION MD_DEGRADED MD_DISKS MD_EXT4_ERRORS
MD_INPUT MD_LEVEL MD_MAX MD_MIN MD_MISMATCH MD_RECHECK MD_SPEED_MAX MD_SPEED_MIN
MEMBER_CLOCK MEMBER_FIELDS MEMBER_INPUT MEMBER_KEY MOUNT_DATA MOUNT_LINE
NULL_RESULT POLICY_ACCESS POLICY_CHANGED_DEV POLICY_CHANGED_GID POLICY_CHANGED_INO
POLICY_CHANGED_MODE POLICY_CHANGED_SIZE POLICY_CHANGED_UID POLICY_CLOSE
POLICY_DIGEST POLICY_EMPTY POLICY_GID POLICY_LOOKUP POLICY_MODE POLICY_OPEN
POLICY_READ POLICY_SIZE POLICY_STAT POLICY_UID SAME_IDS SHUTDOWN
""".split())
DISK = frozenset("""
ATTR_TIME DIAG_DISK DIAG_FIELDS DIAG_FUTURE DIAG_FW DIAG_HEALTH DIAG_KEY
DIAG_LINE DIAG_READY DIAG_TAIL DIAG_TIME DUPLICATE FW HEALTH ID_CHANGED IN_SYNC
MEMBER_MISSING POWER SEQ_FORMAT SEQ_LINE SEQ_ZERO STAMP_CHANGED TEMP
""".split())
MARKERS = frozenset(["PENDING", "OVERFLOW", "PENDING_STAT", "OVERFLOW_STAT"])
FRAME = re.compile(
    rb"(?:a=([1-9][0-9]{0,8}),[1-9][0-9]{0,18} )?([1-9][0-9]{0,9})"
    rb" fail=storage,1 sd1=([A-Z0-9_]+):([0-7]),([A-Z0-9_]+):([0-7]),"
    rb"((?:(?:0|[1-9][0-9]{0,19}),){4})([01?\-]{4}[01?]{2})"
)


def reason(tag, index):
    tag, i = tag.decode('ascii'), int(index)
    if tag in PLAIN and i == 0:
        return dict(code=tag)
    if tag in DISK and 1 <= i <= 2:
        return dict(code=tag, member=i)
    if tag == 'GATE_BIT' and 3 <= i <= 7:
        return dict(code=tag, field=i)
    if tag in MARKERS and 1 <= i <= 2:
        return dict(code=tag, check=i)
    raise ValueError('unknown storage predicate or index')


def decode(raw, expected):
    """Frame without LF, before stripping the private first-sample anchor."""
    if type(raw) is not bytes or len(raw) >= 256:
        raise ValueError('invalid frame size')
    m = FRAME.fullmatch(raw)
    if not m:
        raise ValueError('invalid SD1')
    pid, seq, first, slot, last, last_slot, numbers, bits = m.groups()
    if (type(expected) is not int or int(seq) != expected or expected >= 2**32
            or (expected == 1) != bool(pid) or (pid and int(pid) < 2)):
        raise ValueError('invalid sequence or anchor')
    ns, before, after, stamp = map(int, numbers[:-1].split(b','))
    if max(ns, stamp) >= 2**64 or max(before, after) >= 2**63:
        raise ValueError('counter out of range')
    flags = dict(zip('01?-', ('absent', 'present', 'unreadable', 'not_checked')))
    states = {}
    for i, stage in enumerate(('entry', 'exit', 'after_veto')):
        a, b = bits[2*i:2*i+2].decode('ascii')
        if i < 2 and ((a == '0') == (b == '-') or (i == 0 and a == '-')):
            raise ValueError('invalid marker sequence')
        states[stage] = dict(pending=flags[a], overflow=flags[b])
    return dict(schema='storage-veto-sd1', admitted=False, sequence=expected,
                first=reason(first, slot),
                secondary=None if (last, last_slot) == (b'NONE', b'0') else reason(last, last_slot),
                monotonic_ns=ns or None, generation_before=before or None,
                generation_after=after or None, input_uptime_s=stamp or None,
                markers=states)


def diagnostic_decoder(original):
    """Preserve the supervisor's rejection, anchor checks and exact input."""
    def receive(raw, channel, seq, *args):
        if channel != 'health' or type(raw) is not bytes or b' sd1=' not in raw:
            return original(raw, channel, seq, *args)
        try:
            details = decode(raw, seq)
        except ValueError:
            if len(raw) >= 256:
                raise
            return None, dict(failure='standby-guard-rejected',
                              rejected_frame_hex=raw.hex())
        sample, row = original(raw.partition(b' sd1=')[0], channel, seq, *args)
        if row.get('failure') != 'remote-storage' or row.get('remote_rc') != 1:
            return None, dict(failure='standby-guard-rejected',
                              rejected_frame_hex=raw.hex())
        return sample, dict(row, rejected_frame_hex=raw.hex(), storage_veto=details)
    return receive
