# SPDX-License-Identifier: GPL-3.0-or-later
"""Inject the real private active supervisor decoder into the fixture tests."""
import hashlib
from pathlib import Path
import runpy
import sys
from active_decode import decoder

if not __debug__ or len(sys.argv)<4:
    raise SystemExit('check_decoder.py ACTIVE_SUPERVISOR PREPARED [EMU OPTIONS] FIXTURE')
source = Path(sys.argv.pop(1))
if hashlib.sha256(source.read_bytes()).hexdigest() != '91e6a9b4d1e113044c942f9e55ffc6222d88d5bd69fd6e678fa43a04dc795d9f':
    raise ValueError('unexpected active decoder')
kit = runpy.run_path(str(source))['load_supervisor']()
monitor = kit['pinned'](kit['OUT']/'mv643xx-eth-worktree/docs/evidence/v1.91-rc1/tools/ethernet/guard/ethernet_guard.py',
                         '9cc02c5bc0c6ea14bcc00c8c8e5138145b23cef09dea207d0185e67078460996')
baseline = monitor['Sample'].parse('3200.00,10,0,0,0','irq')


def build(diag):
    receive,timing = kit['supervise'].__globals__['decoder']()
    assert timing=={'health':(4,9,10),'irq':(1,3,8)}
    return decoder(receive,diag,(81,82))


runpy.run_path(str(Path(__file__).with_name('check.py')),
               init_globals={'build':build,'baseline':baseline})

# Exercise foreign success formats and stale cache at the second time stamp.
diag = runpy.run_path(str(Path(sys.argv[1])/'decode.py'))['diagnostic_decoder']
key = 'a'*64
frame = (b'a=407,1000 1 '+key.encode()+
         b' spinning=3210,3205,300 81,3200 82,3190 obs=3210.50,-,0,0,0')
for bad in (frame.replace(b'spinning',b'standby'),frame.replace(b',300 ',b',330 '),
            frame.replace(b'82,',b'83,'),frame.replace(b'81,',b'82,'),
            frame.replace(b',3205,',b',3211,'),frame.replace(b',3190',b',2909'),
            frame.replace(b'3210.50',b'3491.00'),frame.replace(b'3210.50',b'3209.99'),
            frame+b'\n', frame+b' '*256,frame.replace(b'a=407,1000 ',b''),
            frame.replace(b' 1 ',b' 2 ')):
    try:
        build(diag)(bad,'health',1,key,baseline,None)
    except ValueError:
        continue
    raise AssertionError('malformed frame accepted')
consumer = build(diag)
first,row = consumer(frame,'health',1,key,baseline,None)
assert 'failure' not in row
second = frame.split(b' ',1)[1].replace(b'1 ',b'2 ',1).replace(b'3210.50',b'3214.00')
try:
    consumer(second.replace(b'82,3190',b'82,3189'),'health',2,key,baseline,first)
except ValueError:
    pass
else:
    raise AssertionError('regression accepted')
print('13 active decoder rejections passed',file=sys.stderr)
