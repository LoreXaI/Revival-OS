"""Offline v3 RX2R + GROW512 receipts. No implicit TX or HR counters."""
from hashlib import sha256
import re

from diagv3.timing import check


# Expected pair for the unified kit. A and B verify the installed pair separately.
# Order: p1 SHA-256, .notes SHA-256.
PINS = (
    'ffc2a5b8af106fba87c2a8c783717bf0d2b7201e8de6ec0b500f6b6fbfc92744',
    '24c2bbed8ce8e341b38070e6c45357461e2462bd353424ca4ba6051b1dc615b7',
)

PHASES = ('before', 'active', 'end', 'off', 'reopen')
RX_IDLE = [0x52583252, 0, 0, 0, 0, 0, 0]


def keeper(text):
    """The five monotonic snapshots emitted by B's unsigned decimal ra3_emit."""
    check(type(text) is str and text.isascii() and len(text)<=8192 and text.endswith('\n'),
          'keeper framing')
    lines = text[:-1].split('\n')
    check(len(lines)==len(PHASES), 'keeper count')
    stamps, words = [], []
    for phase,line in zip(PHASES,lines):
        fields = line.split(' ')
        check(len(fields)==10 and fields[0]==phase and
              all(re.fullmatch('0|[1-9][0-9]{0,19}',s) for s in fields[1:]), 'keeper syntax')
        stamp,*state = map(int,fields[1:])
        check(0<stamp<2**64 and (not stamps or stamp>=stamps[-1]) and max(state)<2**32,
              'keeper bounds')
        stamps.append(stamp)
        words.append(state)
    return dict(ra=words, phases_ns=dict(zip(PHASES,stamps)),
                keeper_sha256=sha256(text.encode('ascii')).hexdigest())


def dose_log(record):
    check('tx' not in record and 'rx2r' not in record, 'unexpected device receipt in RA dose')
    result = keeper(record['keeper_log'])
    if 'ra' in record:
        check(record['ra']==result['ra'], 'different RA records')
    return result


def exclusion(rx):
    """One separate admission witness, never duplicated inside a timed dose."""
    check(type(rx) is dict and set(rx)<={'before','after','busy_errno','off_errno'},'RX2R keys')
    for key in ('before','after'):
        if key in rx:
            check(rx[key]==RX_IDLE and all(type(v) is int for v in rx[key]), 'RX2R not idle')
    for key in ('busy_errno','off_errno'):
        if key in rx:
            check(type(rx[key]) is int and rx[key]==16, 'RX2R exclusion')
    return len(rx)==4
