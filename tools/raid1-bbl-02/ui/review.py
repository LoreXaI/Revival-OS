"""Verifica dell'archivio privato e proiezione senza identificativi di sessione."""
import hashlib
import json
from pathlib import Path
import re
import sys


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(folder):
    end = json.loads((folder/'end.json').read_text())
    assert set(end) == {'console','start.json'}
    assert all(digest(folder/k) == v for k,v in end.items())
    start = json.loads((folder/'start.json').read_text())
    assert start['case'] == ['raid1',2,'1.0'] and start['tag'] == 'LDMIA-U'
    text = (folder/'console').read_text()
    log = folder.with_suffix('.log')
    lines = log.read_text().splitlines()
    assert any(line.startswith('PASS 401 ') for line in lines)
    assert 'FINISH rc=0' in text and 'VERIFIED LDMIA-U bbl raid1 2 1.0' in text
    assert text.count('BROWSER-SHELL-READY') == text.count('BROWSER-SHELL-DONE') == 1
    before, during = text.split('BROWSER-SHELL-READY')
    assert before.count('payload: OK') >= 2  # kit and mounted data
    assert during.split('BROWSER-SHELL-DONE')[0].count('payload: OK') == 1
    records = re.findall(r'^BBL-RESULT (\d+) (\{.*\})$',text,re.MULTILINE)
    calls = json.loads((folder/'bridge.json').read_text())
    verbs = re.findall(r'^(status|plan|commit) (.*)$',during,re.MULTILINE)
    rows = []
    for line in lines:
        match = re.fullmatch(r'(?:action=)?(status|plan|commit) (admin|viewer|absent|expired) '
                             r'(None|status|plan|commit) (\d+) (\d+) (\w+)',line)
        if match:
            name,role,route,code,size,phase = match.groups()
            assert route == 'None' or route == name
            rows.append([name,role,route!='None',int(code),int(size),phase])
    forwarded = [r for r in rows if r[2]]
    assert len(records) == len(calls) == len(verbs) == len(forwarded)
    statuses, phases, requests, jobs = [], [], [], set()
    for c,(rc,s),(verb,body),row in zip(calls,records,verbs,forwarded):
        payload = (s+'\n').encode()
        assert c == dict(action=verb,rc=int(rc),bytes=len(payload),
                         response_sha256=hashlib.sha256(payload).hexdigest())
        assert row[0]==verb and row[4]==len(payload)-1
        assert row[3]==({0:202 if verb=='commit' else 200,3:409}[int(rc)])
        reply = json.loads(s)
        if verb=='commit':
            requests.append(body)
        if verb=='status':
            statuses.append(reply['managed'])
        if reply.get('job'):
            job=reply['job']
            assert job['mode']=='enable-bbl' and job['phase']==row[5]
            jobs.add(job['id'])
            phases.append(job['phase'])
    assert phases[0]=='queued' and phases[-1]=='prepared'
    assert len(set(requests))==1 and jobs=={json.loads(requests[0])['plan_id']}
    codes = [row[3] for row in forwarded if row[0]=='commit']
    assert codes in ([202],[202,409])
    rejected = [(r[0],r[3]) for r in rows if r[1]=='expired']
    assert rejected == [('status',401),('commit',401),('status',401)]
    first,last = statuses[0],statuses[-1]
    for key in ('array_uuid','filesystem_uuid','members'):
        assert first[key] and first[key]==last[key]
    assert first['state']==last['state']=='mounted'
    assert first['access']==last['access']=='read-only'
    assert last['bbl']=='ready' and last['bbl_export'] is True and not last['integrity_pending']
    drop = 'DROP 202' in lines
    assert not drop or lines.count('JS commit x1')==1
    assert not len(codes)>1 or drop
    return dict(schema=1,boot=start['boot']['kernel'],
                kit={k:start['kit'][k] for k in ('layout','managed','storage-bbl-meta','payload')},
                sources={name:digest(folder/name) for name in ('end.json','bridge.json')} |
                        {'browser_log':digest(log)}, dropped_202=drop,
                confirmed_fetch=1 if 'JS commit x1' in lines else None,
                columns=['action','role','forwarded','http','json_bytes','phase'],rows=rows,
                commit_http=codes, jobs=1, phases=phases,
                managed=dict(same_array_fs_members=True,access='read-only',payload_sha256_match=True,
                             bbl='ready',export_offered=True,integrity_pending=False))


if __name__=='__main__':
    if not __debug__ or len(sys.argv)!=2:
        raise SystemExit('usage: python3 -B review.py PRIVATE_GUEST_DIRECTORY')
    print(json.dumps(review(Path(sys.argv[1])),indent=2))
