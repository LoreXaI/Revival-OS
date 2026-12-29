#!/usr/bin/env python3
"""Verify the two pre-GET exclusions and subsequent releases offline."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from custody import idle, need, verify

PINS = {
    'c4': ('030057a0e7feb11a2fe61abc3d270d5bf2a83882008d6ec3ac1f79be2ee50752',
           'ec6186e656e3145eaf10468f33bab6000bda289c3040c743e87c9e97c4d6db04'),
    'ldmia': ('04b5d6782e67877972bf278d7fd3fe82f228475f608edf539a4a304e9d56e208',
              '108b48e80efca214a135a9ff394f4a405316ef7bd739b64d860deb8c28dfea7a')
}
CLOSE = '472eab6f3f8d6c4734282a638976f7e8fc5a29b689dd31ab338dc92d2aa50828'


def review(b, tag):
    parent, desktop = PINS[tag]
    root = b/f'raid1-opt-01-{tag}-mixed-02'
    count = verify(root, parent)
    raw = (root/'events').read_bytes()
    mirrored = (root/'events.pc').read_bytes().splitlines(keepends=True)
    need(raw == b''.join(r.split(b' ',1)[1] for r in mirrored), 'event mirror')
    rows = [r.split() for r in raw.decode('ascii').splitlines()]
    names = [r[0] for r in rows]
    ms = [int(r[1]) for r in rows]
    need(ms==sorted(ms) and 'READY' not in names and
         not (root/(root.name+'-smb')).exists(), 'unexpected exposure')
    hooks = (root/'hooks.log').read_text().splitlines()
    need(hooks.count('post idle')==2,'post hooks')
    state = json.loads((root/'result.json').read_bytes())
    idle(root,'before')
    release = (b/f'gvfs-release-{tag}-mixed-02-lifecycle.txt').read_bytes()
    need(sha256(release).hexdigest()==desktop and
         release.splitlines()[-1]==b'RELEASED stop runnable','desktop release')
    result = dict(archive_sha256=parent, files=count, desktop_sha256=desktop,
                  events_ms=dict(zip(names,[x-ms[0] for x in ms],strict=True)),
                  initial_final=rows[-1][-1], eligible=False, post_idle=2)
    if tag=='c4':
        need(names==['ARMED','GO','START_ERROR','FINAL'] and rows[-1][2:]==['unverified']
             and state['state']=='interrupted' and not state['remote_cleanup_verified']
             and hooks[0]=='start lock', 'C4 exclusion')
        close=(b/'c4-mixed-02-scope-close.txt').read_bytes()
        need(sha256(close).hexdigest()==CLOSE and close.splitlines()[-1]==b'scope released'
             and b'sync_action idle' in close,'separate release')
        result.update(veto=hooks[0],separate_close_sha256=CLOSE)
    else:
        need(names==['ARMED','GO','ACK','GUARD','CANCEL','RELEASE','FINAL']
             and rows[-1][2:]==['cancelled_verified'] and 'settling identity' in hooks
             and state['native_release_verified'] and state['remote_cleanup_verified']
             and not state['functional_eligible'] and not state['timing_eligible'],'ARM exclusion')
        idle(root,'after')
        result.update(veto='settling identity', elapsed_after_ack_ms=ms[3]-ms[2])
    return result


if __name__=='__main__':
    print(json.dumps({tag:review(Path(sys.argv[1]),tag) for tag in PINS},indent=2,sort_keys=True))
