"""Offline reducer for sealed synthetic ARM926 custody consoles."""
from pathlib import Path
import hashlib, re, json, sys

REASONS = dict(capture='EOF', no_start='EOF', ack='EOF', early='EOF', sig='HUP',
               replace='OBSERVER_EXIT', fail='START_ERROR', guard='GUARD',
               postfail='STOP', bad='PROTOCOL', stop='STOP', expired='EXPIRED',
               ready='EOF', deadline='DEADLINE', ready_hup='HUP', late='START_ERROR',
               slow='SLOW_HOOK', during='STOP', outer_loss='HUP', transient='UNCONFIRMED')
CASES = dict(dry06='ack late slow during replace no_start early sig fail guard postfail bad stop expired',
             dry07='deadline ready',
             dry08='outer_loss transient ready_hup', dry09='capture')
DIGESTS = dict(custody='3dab4b9773264992180f28800737e0e0d5fc4c1730127c03e267101ae97b438c',
               native='13a4fcc138998798f449eacc2e2539b9a337619fd5384485e633da6c23304d60')

def ensure(cond, label):
    if not cond: raise ValueError(label)
def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()

def case(name, text):
    first = re.search(r'^CASE_PASS (\w+)\nGUEST_RESULT (\w+) (\d+)\n', text, re.M)
    ensure(first and first.group(1)==first.group(2)==name, name)
    rc = int(first.group(3))
    ensure('idle\nnone\n0\n\nRC_CUSTODY_0\n' in text,name+' postcondition')
    events = re.findall(r'^([A-Z_]+) (\d+)(?: ([a-z_]+))?$', text[first.end():], re.M)
    hooks = re.findall('^HOOK ([a-z]+)$',text,re.M)
    expected = ['ARMED']
    ensure(text.count('TIMEOUT4\n')==int(name!='no_start'),name+' BusyBox controls')
    if name!='no_start':
        expected += ['GO']
        if name not in ('late','fail'): expected += ['ACK']
        ensure(hooks[:1]==['start'] and hooks[-2:]==['post','post'] and hooks.count('post')==2,name+' hooks')
    else: ensure(not hooks,name+' unexpected hook')
    if name in ('ready','deadline','ready_hup'): expected += ['READY']
    expected += [REASONS[name]]
    cancel = name not in ('no_start','fail','replace')
    if cancel: expected+=['CANCEL']
    ensure(hooks.count('cancel')==int(cancel),name+' FIFO attempts')
    count = 2 if name=='replace' else int(name not in ('no_start','fail'))
    ensure(text.count('md: check of RAID array md0')==count,name+' starts')
    ensure(text.count('md: md0: check interrupted.')==count,name+' withdrawals')
    if name=='replace': status,code='foreign_untouched',3
    elif name in ('postfail','fail','late'): status,code='unverified',4
    elif name=='no_start': status,code='no_start',2
    else:
        status,code='cancelled_verified',137 if name=='outer_loss' else 0
        expected+=['RELEASE']
    ensure([x[0] for x in events]==expected+['FINAL'],(name,events))
    ensure(rc==code and events[-1][2]==status,name+' status')
    times = {key:int(t) for key,t,_ in events}
    ensure(sorted(times.values())==list(times.values()),name+' timestamps')
    if 'READY' in times: ensure(times['READY']-times['ACK']>=35000,name+' premature')
    if 'EXPIRED' in times: ensure(times['EXPIRED']-times['GO']>=10000,name+' expiry')
    if 'DEADLINE' in times: ensure(times['DEADLINE']-times['GO']>=60000,name+' deadline')
    if 'SLOW_HOOK' in times: ensure(times['SLOW_HOOK']-times['GO']>=8000,name+' slow')
    if name=='transient':
        ensure(times['UNCONFIRMED']-times['ACK']>=35000 and times['CANCEL']-times['UNCONFIRMED']>=400,name+' retry')
    if name!='no_start':
        ensure(times['FINAL']-times[REASONS[name]]>=2000,name+' separation')
    progress = [int(x) for x in re.findall(r'check = .*?\((\d+)/8387520\)',text)]
    ensure(len(progress)==hooks.count('owned') and sorted(set(progress))==progress,name+' progress')
    if name=='deadline':ensure(len(progress)>=4,name+' steady samples')
    capture=re.findall('^TIMING ([0-9.]+) ([0-9.]+)$',text,re.M)
    ensure(len(capture)==int(name=='capture'),'capture')
    return dict(timeout4_capture_ms=round(1000*(float(capture[0][1])-float(capture[0][0]))) if capture else None,
                case=name, trigger=REASONS[name], final=status, launcher_rc=rc,
                from_armed_ms={k:t-times['ARMED'] for k,t in times.items()},
                hook_calls=hooks, checked_KiB=progress,
                fixture_exit_conditions=['idle','none','sync_min=0','degraded=0','mismatch_cnt=0'])

def evaluate(script, entries):
    ensure('System halted instead' in script and 'mdadm: stopped /dev/md0' in script,'shutdown')
    ensure(DIGESTS['native']+'  /usr/libexec/revival/storage-maintenance-md' in script,'native')
    ensure('\n6.12.119\n' in script and '8387520 blocks super 1.0 [2/2] [UU]' in script,'array')
    parts=script.split('# sh /mnt/guest-cases.sh ')[1:]
    ensure(len(parts)==len(entries),'count')
    return [case(n,t) for n,t in zip(entries,parts)]

def collect(base):
    records={}
    for folder, sequence in CASES.items():
        d=base/folder
        pins=json.loads((d/'pins.json').read_text())
        for name in ['bench.py','custody','custody-v2.c','guest-cases.sh','hook-guest.sh']:
            f=d/name if (d/name).exists() else base/name
            if name=='custody': f=base/'custody-v2'
            ensure(pins[name]==digest(f),name)
        ensure(pins['busybox']=='2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897','busybox')
        ensure(pins['custody']==DIGESTS['custody'] and pins['storage-maintenance-md']==DIGESTS['native'],'build')
        script=(d/'console').read_bytes().decode().replace('\r','')
        entries=sequence.split()
        cases=evaluate(script,entries)
        for old,new in [('HOOK post\n',''),('idle\nnone\n0\n','idle\nnone\n1\n'),('CANCEL ','CANCEL_X '),('6.12.119\n','6.12.118\n')]:
            corrupted=script.replace(old,new,1)
            try:evaluate(corrupted,entries)
            except ValueError:pass
            else:raise ValueError('negative control '+old)
        records[folder]=dict(inputs_sha256=pins, console_sha256=digest(d/'console'), cases=cases)
    baseline=base/'dry05'
    original=(baseline/'console').read_bytes().decode().replace('\r','')
    ensure('NO_READER ' in original and 'HOOK cancel' not in original and 'TIMEOUT4\n' in original and 'check\n0 / 16775040\n0\n' in original, 'failed baseline')
    before=json.loads((baseline/'pins.json').read_text())
    for name in ['guest-cases.sh','hook-guest.sh','busybox','md-control','storage-maintenance-md','storage-raid-common.sh']:
        ensure(before[name]==records['dry06']['inputs_sha256'][name],'baseline '+name)
    return dict(schema='phy01-md-custody-guest-2',
                excluded_control=dict(native_timeouts=4,case='ack',reason='NO_READER',observed_check='active, disposable guest torn down',console_sha256=digest(baseline/'console'),inputs_sha256=before), platform='QEMU ARM926 6.12.119 VersatilePB',
                topology='RAID1 synthetic, 2 x 8 GiB, metadata 1.0, backend 6 MiB/s/member',
                period_ms=dict(heartbeat_expiry=10000, request_deadline=60000, minimum_settle=35000),
                native_speed_policy='unchanged', storage='guest only', reducer_sha256=digest(base/'review.py'),
                limits=['synthetic policy hook','no physical calendar, boot, temperature or ATA validation',
                        'live owner required','no hard deadline on kernel stalls',
                        'replacement check retired by fixture after foreign_untouched',
                        'launcher KILL recorded separately from controller release',
                        'negative controls per console: post sample, checkpoint, FIFO and kernel version'],
                runs=records)
if __name__ == "__main__":
    print(json.dumps(collect(Path(sys.argv[1]).resolve()), indent=2, sort_keys=True))
