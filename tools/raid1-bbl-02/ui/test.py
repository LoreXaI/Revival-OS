#!/usr/bin/env python3
"""Exercise the packaged SMART controls with loopback-only synthetic data."""
import argparse
from base64 import b64decode, b64encode
import json
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "ui/phase4"))
base = runpy.run_path(str(ROOT / 'ui/phase4/test-storage-bbl.py'))
helpers = base['helpers']
Preview, Fixture, eventually = helpers['Preview'], helpers['Fixture'], helpers['eventually']
API = '/api/storage-layout'
UUID = '4c2564ef:7d2f8a18:bc30e9aa:18c951df'
MODE = 'enable-bbl'
FS = '12345678-9abc-4def-bcde-123456789abc'
MEMBERS = ['a'*64, 'b'*64]
plan = dict(schema=1, mode=MODE, bbl='legacy', plan_id='a'*32, confirmation='123456abcdef',
            array_uuid=UUID, expires_in=120, partition_table='unchanged', filesystem=None,
            filesystem_uuid=FS, layout=[dict(disk=disk, partition=3, role='raid1-member') for disk in MEMBERS])
job = dict(mode=MODE, phase='queued', id=plan['plan_id'])
commits = []
parts = []
CHUNKS = [b64encode(b'a'*4096).decode(), b64encode(b'b'*512).decode()]
fault = ''
denied = False
calls = []
get = Preview.do_GET


def inventory(self):
    if denied and self.path == '/api/admin':
        return self.write(403, dict(result='denied'))
    return get(self)


def management(self, path, action, body):
    assert path == API and self.headers.get('X-Revival-Admin') == '1'
    calls.append(action)
    if action == 'plan':
        assert body == dict(revision=self.layout['revision'], mode=MODE, disks=[])
        if fault == 'stale':
            return self.write(409, dict(message='Inventario cambiato.'))
        status = self.layout['managed']['bbl']
        result = dict(plan) if status == 'legacy' else dict(schema=1, bbl=status, array_uuid=UUID)
        if fault == 'identity':
            result['array_uuid'] = '0'*35
        elif fault == 'members':
            result['layout'] = [plan['layout'][0]]*2
        elif fault == 'short':
            result['expires_in'] = 2
        return self.write(200, result)
    if action == 'commit':
        assert body == dict(plan_id=plan['plan_id'], confirmation=plan['confirmation'], backup=True)
        commits.append(body)
        self.layout['job'] = job
        return self.write(200, dict(schema=1, job=job))
    assert action == 'inspect'
    part = body['part']
    assert body == dict(bbl_export=True, part=part)
    parts.append(part)
    if fault == 'denied':
        return self.write(403, dict(message='Accesso negato.'))
    reply = dict(schema=1, id='2'*32, part=part, parts=2, data=CHUNKS[part])
    if part and fault == 'swapped':
        reply['id'] = '3'*32
    elif fault == 'excess':
        reply['parts'] = 17
    elif fault == 'small':
        reply['data'] = CHUNKS[1]
    elif fault == 'damaged':
        reply['data'] = '!%&='
    return self.write(200, reply)


def exercise(cmd, out):
    global fault, denied
    data = base['sample']()
    data.update(storage_alert=None)
    data['storage_health']['raid'].update(state='healthy', bbl=dict(status='clear'))
    data['storage_protection'].update(mode='normal', reason=None)
    data['storage_protection']['arrays'][0].update(tolerance_remaining=1, bbl=dict(status='clear'))
    layout = Fixture.layout
    layout['arrays'][0].pop('bbl')
    for member in layout['arrays'][0]['members']:
        member.pop('bbl')
    managed = layout['managed'] = dict(bbl='legacy', bbl_export=False, array_uuid=UUID,
                                       state='mounted', access='read-write', members=MEMBERS, filesystem_uuid=FS)
    def js(text):
        return cmd('/execute/sync', {'script': 'const q=id=>document.getElementById("bbl-"+id);'+text, 'args': []})
    def wait(expr):
        try:
            eventually(lambda: js('return !!('+expr+')'))
        except AssertionError:
            print(expr, js("return document.getElementById('smart-bbl')?.innerText"), calls)
            raise
    def click(name):
        js(f'q("{name}").click()')
    def shot(name):
        if out:
            (out/(name+'.png')).write_bytes(b64decode(cmd('/screenshot')))
    def ready():
        wait('document.querySelector("#storage-smart .smart-disk")')
    def submit(value):
        js('q("code").value='+json.dumps(value)+';q("code").dispatchEvent(new Event("input",{bubbles:true}))')
    origin = js('return location.origin')
    url = origin+'/#storage/disks'
    cmd('/url', {'url':url})
    ready()
    assert not calls and not Fixture.calls.count(API)
    assert js('return !document.querySelector("#smart-bbl").hidden && q("export").hidden')
    shot('untouched')
    # Visual alternative inside the existing folded section, not another application path.
    if out:
        js('document.getElementById("storage-protection").append(document.getElementById("smart-bbl"))')
        shot('folded')
        js('document.getElementById("storage-protection").after(document.getElementById("smart-bbl"))')
    click('help-open')
    wait('q("help").open')
    wait('!q("help").getAnimations().length')
    shot('help')
    js('q("help").querySelector("button").click()')
    assert not calls and not Fixture.calls.count(API)
    click('refresh')
    wait('q("state").innerText.includes("assente")')
    assert Fixture.calls.count(API) == 1 and not calls
    assert js('return document.getElementById("storage-summary-raid").textContent') == 'Regolare'
    for status, label in [('ready','entrambe'),('risk','rischio'), ('mixed','diversa'),
                          ('unsupported','non supportata'),('unknown','da verificare')]:
        managed['bbl'] = status
        click('plan')
        wait('!q("plan").disabled && q("state").innerText.includes('+json.dumps(label)+')')
        assert js('return !q("confirm").open') and calls[-1] == 'plan'
        if status == 'mixed':
            shot('mixed')
    managed['bbl'] = 'legacy'
    for fault, text in [('identity','non verificabile'), ('members','non verificabile'), ('stale','cambiato'), ('short','scaduto')]:
        click('plan')
        wait('!q("plan").disabled && q("feedback").innerText.includes('+json.dumps(text)+')')
        assert js('return !q("confirm").open')
    fault = ''
    click('plan')
    wait('q("confirm").open')
    wait('!q("confirm").getAnimations().length')
    shot('confirm')
    submit(plan['confirmation'])
    assert js('return q("commit").disabled')
    click('backup')
    submit('123456abcdee')
    assert js('return q("commit").disabled')
    click('cancel')
    assert not commits and js('return !q("backup").checked && !q("code").value')
    click('plan')
    wait('q("confirm").open')
    click('backup')
    submit(plan['confirmation'])
    assert js('return !q("commit").disabled')
    js('q("commit").click();q("commit").click()')
    wait('q("feedback").innerText.includes("In coda")')
    assert len(commits) == 1 and js('return q("plan").disabled && !q("confirm").open')
    job['phase'] = 'updating'
    cmd('/refresh', {})
    ready()
    wait('q("feedback").innerText.includes("Aggiornamento dei metadati")')
    shot('progress')
    job['phase'] = 'prepared'
    managed.update(bbl='ready', bbl_export=True)
    wait('q("feedback").innerText.includes("completata") && !q("export").hidden')
    assert js('return !sessionStorage.getItem("revival.bbl-pending")')
    shot('ready')
    js('''const make=URL.createObjectURL;
          URL.createObjectURL=b=>{window.file=b;return make.call(URL,b)};
          HTMLAnchorElement.prototype.click=function(){window.saved=this.download}''')
    for fault in ['swapped','excess','small','damaged','denied']:
        click('export')
        wait('!q("export").disabled')
        assert js('return !window.saved && !window.file')
    fault = ''
    click('export')
    wait('window.saved')
    assert parts == [0,1,0,0,0,0,0,1], parts
    js('window.file.text().then(text=>window.payload=JSON.parse(text))')
    wait('window.payload')
    assert js('return window.payload') == dict(schema=1, id='2'*32, base64=CHUNKS)
    assert js('return window.saved') == 'revival-bbl-'+'2'*32+'.json'
    job.update(phase='partial', failed_stage='restoring')
    click('refresh')
    wait('q("feedback").innerText.includes("assistenza")')
    shot('partial')
    js('location.hash="storage/layout"')
    wait('document.querySelector("#layout-job")?.innerText.includes("Ripristino dei servizi")')
    shot('layout')
    layout['job'] = dict(mode='create-primary-raid1', phase='prepared', bbl='mixed')
    cmd('/refresh', {})
    wait('document.querySelector("#layout-job .settings-notice a")?.hash==="#storage/disks"')
    assert js('return document.querySelector("#layout-job .settings-notice").innerText.includes("diversa")')
    shot('created')
    assert len(commits) == 1
    print('PASS compatibility states, stale plan, confirmation, refresh, terminal status, export, storage job')
    layout['job'] = None
    managed.update(bbl='legacy', bbl_export=False)
    cmd('/url', {'url':origin+'/review'})
    js('''const frame=document.createElement("iframe");
       Object.assign(frame.style,{width:"390px",height:"900px",border:"0"});
       frame.src="/#storage/disks";document.body.append(frame);''')
    doc = 'document.querySelector("iframe").contentDocument'
    wait(doc+'.querySelector("#storage-smart .smart-disk")')
    def mobile(name):
        assert js('return '+doc+'.documentElement.scrollWidth <= 390')
        if out:
            el = next(iter(cmd('/element', {'using':'css selector','value':'iframe'}).values()))
            (out/(name+'.png')).write_bytes(b64decode(cmd(f'/element/{el}/screenshot')))
    mobile('mobile')
    js(doc+'.getElementById("bbl-plan").click()')
    wait(doc+'.getElementById("bbl-confirm").open')
    wait('!'+doc+'.getElementById("bbl-confirm").getAnimations().length')
    mobile('mobile-confirm')
    denied = True
    cmd('/url', {'url':url})
    ready()
    assert js('return document.querySelector("#smart-bbl").hidden')
    before = len(calls), Fixture.calls.count(API)
    click('plan')
    click('export')
    assert before == (len(calls), Fixture.calls.count(API))
    print('PASS 390px, non-admin denial, no automatic SMART probe')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--screenshots', type=Path)
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True, exist_ok=True)
    Preview.management = management
    Preview.do_GET = inventory
    with TemporaryDirectory() as work:
        helpers['dashboard']['build_public'](Path(work), packages=True, media=True)
        with helpers['browser_session'](Path(work)) as command:
            exercise(command, args.screenshots)
