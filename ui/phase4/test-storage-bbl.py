#!/usr/bin/env python3
"""Exercise the published dashboard with isolated RAID1 BBL fixtures in Firefox."""
import argparse
from base64 import b64decode
import json
from pathlib import Path
import runpy
from tempfile import TemporaryDirectory

helpers=runpy.run_path(str(Path(__file__).with_name('test-storage-bays.py')))
Fixture=helpers['Fixture']
eventually=helpers['eventually']


def sample():
    bbl=dict(status='overlap',affected=3,unknown=0,sectors=[48,16],pending=[8,0],flags=[1,2],overlap=8)
    helpers['install_inventory']([helpers['disk'](1,'md0'),helpers['disk'](2,'md0')],[
        dict(name='md0',level='raid1',state='clean',missing=0,tolerance_remaining=0,
             availability='read-write',bbl=bbl)])
    data=Fixture.telemetry_override
    data['storage_health']['raid'].update(bbl=bbl,state='warning')
    data['storage_protection'].update(mode='warning',reason='raid-bbl-overlap')
    data['storage_alert']=dict(id='8'*32,code='raid-bbl-overlap',severity='error',bay=None,acknowledged=False)
    data['storage_events']=dict(schema=1,events=[dict(time=1731731216,severity='error',
        code='raid-bbl-overlap',message='md0 · Settori difettosi su entrambe le copie, possibile perdita di dati')])
    data['raid']=[dict(name='md0',level='raid1',state='clean',degraded=0,members=2)]
    Fixture.layout['disks']=[dict(Fixture.storage_disk,id=key*64,device='/dev/'+disk['name'],
        port=disk['ata_port'],smart_identity=disk['identity'],model=disk['model'],size_bytes=disk['capacity_bytes'],
        bay=disk['bay'],partitions=[dict(number=3,size_bytes=3_900_000_000_000,start_bytes=0)])
        for key,disk in zip('ab',data['storage_health']['disks'])]
    Fixture.layout['arrays']=[dict(device='/dev/md0',uuid='4c2564ef:7d2f8a18:bc30e9aa:18c951df',
        level='raid1',member_count=2,state='clean',bbl=bbl,sync_action='idle',degraded=0,mounted=True,
        mountpoints=['/srv/revival/data'],members=[
            dict(slot=i,device=f'/dev/sd{letter}3',state='in_sync',bbl=dict(status='risk',
                **{field:bbl[field][i] for field in ('sectors','pending','flags')}))
            for i,letter in enumerate('bc')])]
    return data


def exercise(command,out,baseline):
    def js(text):
        return command('/execute/sync',{'script':text,'args':[]})

    def screenshot(label):
        if out:
            (out/(label+'.png')).write_bytes(b64decode(command('/screenshot')))

    data=sample()
    command('/url',{'url':js('return location.origin')+'/#storage/disks'})
    eventually(lambda: js("return !!document.querySelector('#storage-smart .smart-disk')"))
    screenshot('disks')
    if baseline:
        return

    def wait(expression):
        eventually(lambda: js('return '+expression))

    def click(selector):
        js(f'document.querySelector({json.dumps(selector)}).click()')

    def visit(route):
        js(f'location.hash={json.dumps(route)}')

    def refresh():
        previous=Fixture.telemetry_samples
        click('#telemetry-refresh')
        eventually(lambda: Fixture.telemetry_samples>previous and
                   js("return document.querySelector('#telemetry-refresh').getAttribute('aria-disabled') !== 'true'"))

    assert js("return !performance.getEntriesByType('resource').some(e=>/storage-layout|workload=/.test(e.name))")
    assert js("return document.querySelector('#storage-summary-raid').textContent")=='Settori a rischio su entrambe le copie'
    assert js("return document.querySelector('#storage-hardware-message').textContent.includes('Verifica subito il backup')")
    click('#storage-hardware-ack')
    wait("document.querySelector('#storage-hardware-ack').hidden && !document.querySelector('#storage-hardware-alert').hidden")
    assert Fixture.storage_alert_acknowledged
    click('#storage-protection summary')
    rows=js("""return [...document.querySelectorAll('[aria-label="Segnalazioni RAID1"] tbody tr')]
        .map(row=>[...row.cells].map(cell=>cell.textContent))""")
    assert rows==[['md0','0','48','8','8','Errore di scrittura'],
                  ['md0','1','16','0','8','Sostituzione richiesta']],rows
    assert not js("return document.querySelector('#storage-protection-mode').textContent.includes('Verifica subito')")
    screenshot('sectors')
    visit('')
    wait("document.querySelector('#latest-storage-alert-label').textContent.includes('Presa visione registrata')")
    assert js("return document.querySelector('#volume-overview').textContent.includes('Settori a rischio su entrambe le copie')")
    screenshot('overview')
    visit('storage')
    wait("document.querySelector('.bay-volumes button .bay-warning') !== null")
    click('#storage-technical-toggle')
    wait("document.querySelector('#raid').textContent.includes('Settori a rischio su entrambe le copie')")
    wait("document.querySelector('#bay-detail')?.textContent.includes('Ridondanza a rischio')")
    screenshot('storage')
    visit('storage/layout')
    wait("document.querySelector('.layout-array-summary')?.textContent.includes('Settori a rischio su entrambe le copie')")
    click('.layout-array-summary')
    js("document.querySelector('.layout-array').scrollIntoView({block:'center'})")
    assert js("return document.querySelector('.layout-array-members').textContent.includes('Sostituzione richiesta')")
    screenshot('members')
    visit('storage/events')
    wait("document.querySelector('#storage-event-list li')?.textContent.includes('entrambe le copie')")
    refresh()
    assert js("return document.querySelectorAll('#storage-event-list li').length")==1
    screenshot('events')
    visit('hardware')
    wait("!!document.querySelector('#diagnostic-open')")
    click('#diagnostic-open')
    report=json.loads(js("return document.querySelector('#diagnostic-report pre').textContent"))
    assert report['raid_bbl_status']=='overlap' and report['raid_bbl_overlap_sectors']==8
    assert report['raid_bbl_role_0_flags']==1 and report['raid_bbl_role_1_sectors']==16
    assert 'md0' not in str(report) and '/dev/' not in str(report)
    wait("document.querySelector('#diagnostic-report').getAnimations().every(a => a.playState==='finished')")
    screenshot('diagnostic')
    click('#diagnostic-report button')
    visit('storage/disks')
    wait("!!document.querySelector('#storage-smart .smart-disk')")
    raid=data['storage_health']['raid']
    protection=data['storage_protection']
    bbl=raid['bbl']
    for state,code,expected in [('risk','raid-bbl','Ridondanza a rischio'),
                                ('unknown','raid-bbl-unknown','Settori da verificare')]:
        bbl.update(status=state,overlap=0,sectors=[0,0],pending=[0,0],flags=[1,0] if state=='risk' else [0,0],
                   unknown=3 if state=='unknown' else 0,affected=1 if state=='risk' else 0)
        data['storage_alert'].update(id=code[-1].encode().hex()*16,code=code,
                                     severity='warning' if state=='unknown' else 'error')
        raid.update(state='unavailable' if state=='unknown' else 'warning')
        protection.update(reason=code)
        protection['arrays'][0]['tolerance_remaining']=None if state=='unknown' else 0
        refresh()
        assert js("return document.querySelector('#storage-summary-raid').textContent")==expected
        assert js("return !document.querySelector('#storage-hardware-ack').hidden")
        assert not js("return document.querySelector('#storage-hardware-message').textContent.includes('Anomalia hardware')")
        screenshot(state)
    data['storage_alert']=None
    bbl.update(status='clear',unknown=0)
    raid.update(state='healthy')
    protection.update(mode='normal',reason=None)
    protection['arrays'][0]['tolerance_remaining']=1
    data['storage_events']['events'].append(dict(time=1731731217,severity='info',code='raid-bbl-cleared',
        message='md0 · Nessuna anomalia MD residua visibile, integrità dei dati da verificare'))
    refresh()
    assert js("return document.querySelector('#storage-hardware-alert').hidden")
    assert js("return document.querySelector('#storage-summary-raid').textContent")=='Regolare'
    screenshot('clear')
    for state, expected in (('absent', 'Array assente'), ('unmanaged', 'Array non gestito')):
        raid.update(state=state, bbl=None)
        refresh()
        assert js("return document.querySelector('#storage-summary-raid').textContent") == expected
    raid.update(state='healthy')
    del raid['bbl'],protection['arrays'][0]['bbl']
    refresh()
    assert js("""return !document.querySelector('[aria-label="Segnalazioni RAID1"]')""")
    visit('storage/events')
    wait("document.querySelectorAll('#storage-event-list li').length===2")
    assert js("return document.querySelector('#storage-event-list li').textContent.includes('integrità dei dati')")
    sample()
    command('/url',{'url':js('return location.origin')+'/review'})
    js("""const frame=document.createElement('iframe');
          Object.assign(frame.style,{width:'390px',height:'900px',border:'0'});
          frame.src='/#storage/disks'; document.body.append(frame);""")
    wait("document.querySelector('iframe').contentDocument.querySelector('#storage-hardware-message')?.textContent.includes('backup')")
    js("document.querySelector('iframe').contentDocument.querySelector('#storage-protection summary').click()")
    assert js("const doc=document.querySelector('iframe').contentDocument; return doc.documentElement.scrollWidth<=390")
    if out:
        identity=next(iter(command('/element',{'using':'css selector','value':'iframe'}).values()))
        (out/'mobile.png').write_bytes(b64decode(command(f'/element/{identity}/screenshot')))
    print('PASS RAID1 BBL overlap, role flags, risk, unknown, visibility, acknowledgement, history, diagnostics and legacy')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--screenshots',type=Path)
    parser.add_argument('--baseline',action='store_true')
    args=parser.parse_args()
    if args.screenshots:
        args.screenshots.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory() as work:
        helpers['dashboard']['build_public'](Path(work),packages=True,media=True)
        with helpers['browser_session'](Path(work)) as command:
            exercise(command,args.screenshots,args.baseline)
