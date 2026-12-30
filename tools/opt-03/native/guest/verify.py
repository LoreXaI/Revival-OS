"""Extract and recheck ARM926 supervision exercise, without exposing original paths or console."""
import hashlib, json, pathlib, sys
d=pathlib.Path(sys.argv[1])
digest=lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
if not __debug__: raise RuntimeError('assertions mandatory')
pins={pathlib.Path(p).name:h for h,p in (s.split('  ',1) for s in (d/'inputs.sha256').read_text().splitlines())}
for file in ('run.sh','guest.sh'):
    assert digest(pathlib.Path(file))==pins[file]
assert digest(d/'tools.raw')==pins['tools.raw']
assert digest(d/'files/sn') in pins.values()
lines=(d/'console').read_text(errors='replace').splitlines()
for name,sha in (('/mnt/sn',digest(d/'files/sn')),('/usr/sbin/revival-supervise','313dfe956fca8536f8ebf1ee65e8ee9730d61bdf25a43e0c443898bc3979d2d9'),('/etc/init.d/S58revival-supervise','290187591f594c5e717211ca069ef89bf4bf7d22ac4ccbe0b3ee503aa25c508a'),('/bin/busybox','2140553f24b1b34d1e29cba688e003dab85dca619bee1d67102a1e748979a897')):
    assert lines.count(sha+'  '+name)==1
    pins[pathlib.Path(name).name]=sha
for prefix in ('/dev/root / ext4 ro,','/dev/sdb /mnt ext4 ro,','sysfs /sys sysfs ro,','proc /proc proc rw,'):
    assert any(line.startswith(prefix) for line in lines)
keep=[line for line in lines if line.startswith(('SN_OBSERVE ','SNAP ','RESULT ','DONE=')) or line in ['PRESTOP_OK','SERIAL_STOP_WAIT','FALLBACK_OK','S58_RESTORED','GUEST_OK']]
assert [line.split()[1] for line in keep if line.startswith('SN_OBSERVE ')]==['reason='+s for s in ('lock','array','busy','busy','control','control')],keep
assert [line for line in keep if line.startswith('SNAP ')]==['SNAP shutdown','SNAP maintenance','SNAP shutdown']
assert keep[-3:]==['S58_RESTORED','GUEST_OK','DONE=0']
for item in ['PRESTOP_OK','SERIAL_STOP_WAIT','FALLBACK_OK']:
    assert keep.count(item)==1
assert keep.count('RESULT /mnt/sn run 0')==3
import re
markers=[s for s in lines if s.startswith('SN_CYCLE ')]
assert len(markers)==1,markers
m=re.fullmatch(r'SN_CYCLE start_ns=(\d+) stop_ns=(\d+) reason=control mask=0 fallback=1 rc=0',markers[0])
assert m and int(m[1])>0 and int(m[2])-int(m[1])>=200000000
assert lines.index('FD7_ONLY fallback') < lines.index('FD7_ONLY delay') < lines.index(markers[0])
assert pins['pipe.c']==digest(pathlib.Path('pipe.c')) and pins['pipe']==digest(d/'files/pipe')
print(json.dumps(dict(profile='ARM926 VersatilePB -nic none, maintenance, no array, synthetic FIFO',pins=pins,console=digest(d/'console'),events=keep,markers=markers,fd7_only=["fallback","delay"]),indent=2,sort_keys=True))
