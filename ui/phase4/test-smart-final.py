#!/usr/bin/env python3
"""Check SMART progress and admin controls on packaged assets, local Firefox only."""
import argparse
from base64 import b64decode
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

helpers = runpy.run_path(str(Path(__file__).with_name('test-storage-bays.py')))
Fixture = helpers['Fixture']
eventually = helpers['eventually']
base = '/api/storage-layout?action='
database = dict(ok=True, available=True, source='builtin', revision=5610, rollback=False,
                updated_at=None)
requests = []
rejections = {}
administrator = True
original_get = Fixture.do_GET
original_post = Fixture.do_POST


def get(self):
    if self.path == "/api/admin" and not administrator:
        return self.write(403, dict(result="denied"))
    if self.path == base + 'smart-db':
        requests.append('db')
        return self.write(200 if database else 400, database)
    original_get(self)


def post(self):
    if not self.path.startswith(base + 'smart-'):
        return original_post(self)
    assert self.headers['X-Revival-Admin'] == '1'
    assert json.loads(self.rfile.read(int(self.headers['Content-Length']))) == {}
    action = self.path[len(base):]
    requests.append(action)
    if action == 'smart-update':
        database.update(source='updated', rollback=True, revision=5670, updated_at=1798770000)
        return self.write(200, database)
    if action == 'smart-rollback':
        return self.write(409, dict(ok=False, error='busy'))
    assert action in ('smart-long-pause', 'smart-long-resume','smart-short-pause','smart-short-resume')
    if action in rejections:
        status, error = rejections.pop(action)
        return self.write(status, dict(ok=False,error=error))
    self.write(200, dict(ok=True))


def sample():
    helpers['install_inventory']([helpers['disk'](1,'md0'), helpers['disk'](2,'md0')],[
        dict(name='md0', level='raid1', state='clean', missing=0, tolerance_remaining=1,
             availability='read-write')])
    data = Fixture.telemetry_override
    now = 1798790400
    history = [dict(role=0, result='passed', started=now-86400, observed=now-78400,
                    duration_min_seconds=7800, duration_max_seconds=8100, recommended_minutes=132)]
    t = dict(role=0, now=now, started=now-6400, observed=now-32, uptime_seconds=415036,
             remaining_percent=20, temperature=34, recommended_minutes=132, history=history)
    jobs = [dict(job='smart-long', enabled=True, state='running', paused=False, progress=dict(completed=0,total=2),
                 members=['in_progress',None], due=now-6800, telemetry=t),
            dict(job='smart-short', enabled=True, state='scheduled', paused=False, telemetry=dict(history=[]))]
    data.update(mounts=[dict(name='/srv/revival/data', readonly=False)],
                storage_maintenance=dict(schema=1, job='smart-long', status='running', volume='primary', level='raid1',
                                        member_count=2, jobs=jobs),
                sensors=[dict(fan_rpm=1140)], uptime_seconds=415038)
    return data


def exercise(command, out):
    global administrator
    def js(text):
        return command('/execute/sync',{'script':text,'args':[]})

    def wait(expression):
        eventually(lambda: js('return ' + expression))

    def click(selector):
        js(f'document.querySelector({json.dumps(selector)}).click()')

    def screenshot(label):
        if out:
            (out/(label+'.png')).write_bytes(b64decode(command('/screenshot')))

    def render():
        js('window.revivalDashboard.storageHealth('+json.dumps(data)+')')

    def text(selector='#smart-tests'):
        return js(f'return document.querySelector({json.dumps(selector)}).innerText')

    data = sample()
    url = js('return location.origin')
    command('/url',{'url':url+'/#storage/disks'})
    wait("document.querySelector('#smart-db-version').textContent.includes('5610')")
    assert requests == ['db'], requests
    job = data['storage_maintenance']['jobs'][0]
    t = job['telemetry']
    row = '#smart-tests .smart-test:first-of-type'
    submit = '#smart-admin-confirm .primary'
    wait("document.querySelector('#smart-tests progress')?.value===80")
    for value in ('Test SMART esteso · In corso','HDD 1','0/2','80%','34','storico HDD','1140','34 s'):
        assert value in text(), (value,text())
    assert 'Riconoscimento dischi non disponibile' in text('#smart-db-version')
    assert 'HDD 2 in attesa' in text()
    screenshot('running')
    # The firmware's recommended duration and fixed scheduler alarms are independent.
    t.update(recommended_minutes=None, remaining_percent=40)
    render()
    assert js("return document.querySelector('#smart-tests progress').value===60")
    assert js("return document.querySelectorAll('.smart-key-metrics dd')[1].textContent==='n.d.'")
    for remaining, expected in ((10,'90%'), (0,'Esito da confermare')):
        t['remaining_percent'] = remaining
        render()
        assert expected in text()
    t.update(remaining_percent=20, recommended_minutes=132, started=t['now']-172800)
    job.update(reason='slow_smart')
    render()
    assert 'sorveglianza raggiunta (48 ore)' in text() and 'raccomandata superata' not in text()
    screenshot('long')
    job.update(reason=None)
    t['started'] = t['now']-6400
    data['uptime_seconds'] = t['uptime_seconds']-1
    render()
    assert 'Campione assente' in text() and '80%' not in text()
    data['uptime_seconds'] = t['uptime_seconds']+2
    render()
    js("document.querySelector('.smart-test-info dl').style.display='block'")
    screenshot('alternative')
    js("document.querySelector('.smart-test-info dl').style.display=''")
    click(row+' summary')
    assert 'Superato' in text() and '2 h 10 min' in text()
    screenshot('history')
    click(row+' summary')
    click(row+' button')
    assert 'continua nel disco' in text('#smart-admin-confirm')
    # The scheduler will not admit a pause or resume for another level,
    # an incomplete geometry or an array with more than two members.
    for level, members in (('raid5', 3), ('raid10', 2), ('raid1', 3), (None, 2), ('raid1', None)):
        data['storage_maintenance'].update(level=level, member_count=members)
        render()
        assert not js("return document.querySelector('#smart-admin-confirm').open")
        assert js("return [...document.querySelectorAll('#smart-tests button')].every(b=>b.disabled && b.hidden)")
        click(row+' button')
        click(submit)
        assert requests == ['db'], requests
    data['storage_maintenance'].update(level='raid1', member_count=2)
    render()
    click(row+' button')
    click(submit)
    wait("document.querySelector('#smart-test-message').textContent.includes('registrata')")
    assert requests == ['db','smart-long-pause']
    t.update(observed=t['now']-330)
    job.update(paused=True)
    data['storage_cooling_request'] = 'full'
    data['sensors'] = []
    render()
    assert 'Campione scaduto' in text() and 'Nuovi avvii sospesi' in text()
    assert not js("return !!document.querySelector('#smart-tests progress')")
    assert 'Raffreddamento massimo richiesto' in text() and 'RPM' not in text()
    screenshot('stale')
    click(row+' button')
    click(submit)
    eventually(lambda: requests[-1] == 'smart-long-resume')
    t.update(observed=t['now']-31, role=1)
    job.update(paused=False)
    render()
    assert 'ritmo indicativo' in text() and 'storico HDD' not in text()
    t.update(observed=None, role=None, remaining_percent=None, temperature=None)
    render()
    assert 'Dati insufficienti' in text() and 'Disco da confermare' in text()
    job.update(state='pending', paused=False, members=['passed',None], reason='standby', due=t['now']-130000,
               progress=dict(completed=1,total=2))
    data['storage_maintenance'].update(status='deferred', job=None)
    render()
    for value in ('1/2','standby','HDD 1 superato','HDD 2 in attesa','Ripresa dopo'):
        assert value in text(), (value,text())
    screenshot('partial')
    def reject(action, status, code, expected, target=row):
        count = len(requests)
        rejections[action] = (status,code)
        click(target+' button')
        click(submit)
        wait("document.querySelector('#smart-test-message').hasAttribute('data-error')")
        assert expected in text(target), text(target)
        assert js("const node=document.querySelector('#smart-test-message');"
                  "return node.offsetWidth>0 && node.getBoundingClientRect().bottom<=innerHeight+1")
        assert requests[count:] == [action], requests
        render()
        assert expected in text(target) and 'registrata' not in text(target)
    reject('smart-long-pause',503,'schedule_unavailable','Pausa non confermata')
    assert '1/2' in text() and 'Pausa avvii' in text()
    screenshot('pause-failed')
    job.update(paused=True)
    render()
    assert 'Ripresa su richiesta' in text() and 'Riprendi avvii' in text()
    reject('smart-long-resume',503,'schedule_unavailable','Ripresa non confermata')
    assert '1/2' in text() and 'Riprendi avvii' in text()
    screenshot('resume-failed')
    short = '#smart-tests .smart-test:last-of-type'
    reject('smart-short-pause',403,'forbidden','Autorizzazione amministrativa richiesta',short)
    data['storage_maintenance']['jobs'][1].update(paused=True)
    render()
    reject('smart-short-resume',409,'busy','Servizio occupato',short)
    # Dropped identity association removes history from the very next snapshot.
    t['history'] = []
    render()
    assert js("return document.querySelector('#smart-tests details').hidden")
    assert 'HDD 1 superato in' not in text()
    js("document.querySelector('#smart-db').scrollIntoView({block:'center'})")
    screenshot('database')
    click('#smart-db .smart-help')
    assert 'Internet' in text('#smart-db-help')
    wait("document.querySelector('#smart-db-help').getAnimations().length===0")
    screenshot('help')
    click('#smart-db-help button')
    click('#smart-db-update')
    click(submit)
    wait("document.querySelector('#smart-db-version').textContent.includes('5670')")
    click('#smart-db-restore')
    click(submit)
    wait("document.querySelector('#smart-db-message').textContent.includes('non confermata')")
    assert requests == ['db','smart-long-pause','smart-long-resume','smart-long-pause','smart-long-resume',
                        'smart-short-pause','smart-short-resume','smart-update','smart-rollback'], requests
    data['storage_maintenance'].pop('jobs')
    render()
    assert js("return document.querySelector('#smart-tests').hidden && document.querySelector('#smart-db').hidden")
    data = sample()
    command('/url',{'url':url+'/review'})
    js("""const frame=document.createElement('iframe');
          Object.assign(frame.style,{width:'390px',height:'900px',border:'0'});
          frame.src='/#storage/disks'; document.body.append(frame);""")
    doc = "document.querySelector('iframe').contentDocument"
    wait(doc+".querySelector('#smart-tests progress')?.value===80")
    assert js('return '+doc+'.documentElement.scrollWidth <= 390')
    if out:
        identity=next(iter(command('/element',{'using':'css selector','value':'iframe'}).values()))
        (out/'mobile.png').write_bytes(b64decode(command(f'/element/{identity}/screenshot')))
    js(doc + ".querySelector('#smart-db .smart-help').click()")
    wait(doc + ".querySelector('#smart-db-help').open")
    wait(doc + ".querySelector('#smart-db-help').getAnimations().length===0")
    assert js("const node=" + doc + ".querySelector('#smart-db-help');" +
              "return node.scrollWidth<=node.clientWidth && node.getBoundingClientRect().right<=390")
    if out:
        (out/'mobile-help.png').write_bytes(b64decode(command(f'/element/{identity}/screenshot')))
    js(doc + ".querySelector('#smart-db-help button').click()")
    rejections['smart-long-pause'] = (503, 'schedule_unavailable')
    js(doc + ".querySelector('#smart-tests button').click()")
    js(doc + ".querySelector('#smart-admin-confirm .primary').click()")
    wait(doc + ".querySelector('#smart-test-message').textContent.includes('Pausa non confermata')")
    assert js("const node=" + doc + ".querySelector('#smart-test-message');" +
              "return node.offsetWidth>0 && node.scrollWidth<=node.clientWidth && node.getBoundingClientRect().bottom<=900")
    if out:
        (out/'mobile-veto.png').write_bytes(b64decode(command(f'/element/{identity}/screenshot')))
    # A previous broker can serve telemetry but lacks SMART-ADMIN.
    database.clear()
    count = len(requests)
    command('/url', {'url':url+'/#storage/disks'})
    eventually(lambda: len(requests) > count)
    wait("document.querySelector('#smart-tests progress')?.value===80")
    wait("document.querySelector('#smart-db-version').textContent.includes('non disponibili')")
    assert js("return document.querySelector('#smart-db').hidden && "
              "[...document.querySelectorAll('#smart-tests button')].every(b=>b.hidden && b.disabled)")
    click(row + ' button')
    assert not js("return document.querySelector('#smart-admin-confirm').open")
    assert requests[count:] == ['db'], requests
    screenshot('core')
    # The old broker cannot expose actions. A read-only session never probes it.
    administrator = False
    database.update(ok=True,available=True,source='builtin',revision=5610,rollback=False)
    count = len(requests)
    command('/refresh',{})
    wait("document.querySelector('#smart-tests progress')?.value===80")
    assert js("return document.querySelector('#smart-db').hidden && "
              "[...document.querySelectorAll('#smart-tests button')].every(b=>b.hidden && b.disabled)")
    click(row + ' button')
    assert not js("return document.querySelector('#smart-admin-confirm').open")
    assert len(requests) == count
    sample_data = data['storage_maintenance']
    sample_data.update(reason='slow_smart')
    sample_data['jobs'][0].update(reason='slow_smart')
    command('/url', {'url':url+'/review'})
    command('/url', {'url':url+'/#storage/maintenance'})
    wait("document.querySelector('#maintenance-status')?.textContent.includes('48 ore')")
    assert '48 ore' in text('#maintenance-jobs') and 'durata prevista' not in text('#maintenance-status')
    screenshot('maintenance')
    sample_data.update(job='smart-short')
    sample_data['jobs'][0].update(reason='standby',state='pending',paused=True,admission='ordinary')
    sample_data['jobs'][1].update(reason='slow_smart',state='running')
    js("window.revivalAssets.renderStorageMaintenance("+json.dumps(sample_data)+",false)")
    assert '45 minuti' in text('#maintenance-status') and '45 minuti' in text('#maintenance-jobs')
    assert 'In pausa' in text('#maintenance-jobs') and '48 ore' not in text('#maintenance-jobs')
    assert 'Avvio possibile' not in text('#maintenance-jobs')
    assert len(requests) == count
    print('PASS SMART progress, unknown duration, 48 h/45 min, history, stale, pause/resume, veto, RAID1:2, '
          'partial, database, CORE, read-only, maintenance, mobile')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--screenshots',type=Path)
    parser.add_argument('--public',type=Path,help='web assets extracted from a release image')
    args = parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    Fixture.do_GET = get
    Fixture.do_POST = post
    with TemporaryDirectory() as work:
        public = args.public or Path(work)
        if not args.public:
            helpers['dashboard']['build_public'](public,packages=True,media=True)
        with helpers['browser_session'](public) as command:
            exercise(command,args.screenshots)
