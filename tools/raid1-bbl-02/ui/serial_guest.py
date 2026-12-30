"""Private serial link to the isolated guest from BBL-02. No guest network."""
import hashlib
import json
from pathlib import Path
import runpy
import shutil
import sys

HERE = Path(__file__).resolve().parent
MD = HERE.parent/'md'
END = 'BROWSER-SHELL-DONE'
LOOP = r'''
set +x
echo BROWSER-SHELL-READY
while read -r verb payload; do
    case "$verb" in
      status|plan|commit) ;;
      done) break ;;
      *) exit 61 ;;
    esac
    rc=0
    printf '%s' "$payload" | "$layout" "$verb" >/tmp/api.out || rc=$?
    printf 'BBL-RESULT %s ' "$rc"
    cat /tmp/api.out
done
grep -q '"phase":"prepared"' "$state/storage-layout-job.json"
(cd "$data" && sha256sum -c /mnt/payload.sha)
test "$(cat /sys/block/md0/md/degraded)" = 0
test "$(cat /sys/block/md0/md/sync_action)" = idle
echo BROWSER-SHELL-DONE
set -x
'''


def run(work,browser,lab,v,lcd,output,seed,extra):
    sys.path.append(str(MD))
    runner=runpy.run_path(str(MD/'guest.py'))
    launch,_=runner['inputs'](lab,v,lcd)
    for i in range(2):
        member=seed/f'member{i}'
        assert member.is_file() and not member.is_symlink() and member.stat().st_size==68<<20
    folder=work/'extra'
    folder.mkdir()
    for name in ('layout','managed','storage-bbl-meta'):
        src=extra/name
        assert src.is_file() and not src.is_symlink()
        shutil.copyfile(src,folder/name)
    (folder/'scenario').write_text('clean\n')
    original=(HERE.parent/'job.sh').read_text()
    script=work/'script'
    script.write_text(original[:original.index('$layout status >/run/status')] + LOOP +
                      original[original.rindex('if test "$scenario" = idle; then'):])
    old=launch.exact
    calls=[]
    commits=[]
    def spawn(*args,**kwargs):
        g=old(*args,**kwargs)
        real=g.expect
        def layout(action,body):
            assert action in ('status','plan','commit')
            assert len(body)<1024 and all(32<=c<127 for c in body)
            if action=='plan':
                data=json.loads(body)
                assert data['mode']=='enable-bbl' and not data['disks']
            if action=='commit':
                assert not commits or commits==[body]
                commits.append(body)
            g.sendline(action+' '+body.decode('ascii'))
            real(r'BBL-RESULT ([0-9]+) (\{[^\r\n]*\})\r*\n',timeout=25)
            rc=int(g.match.group(1))
            answer=g.match.group(2).encode('utf-8')+b'\n'
            calls.append(dict(action=action,rc=rc,bytes=len(answer),
                              response_sha256=hashlib.sha256(answer).hexdigest()))
            return rc,answer
        def expect(pattern,*a,**kw):
            if pattern=='# $' and not a and not kw:
                real(r'BROWSER-SHELL-READY\r*\n',timeout=40)
                browser(layout)
                g.sendline('done')
                real(END,timeout=10)
            return real(pattern,*a,**kw)
        g.expect=expect
        return g
    launch.exact=spawn
    try:
        runner['boot'](lab,v,lcd,output,script,seed,folder)
    finally:
        launch.exact=old
    assert [r['rc'] for r in calls if r['action']=='commit'] in ([0],[0,3])
    (output/'bridge.json').write_text(json.dumps(calls,indent=2)+'\n')
