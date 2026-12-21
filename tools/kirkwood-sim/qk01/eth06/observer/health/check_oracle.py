"""One nominal snapshot only, same trusted private mock path for both readers."""
from pathlib import Path
import hashlib, subprocess, sys, tempfile
from fixture import args, create_health, locked, digest
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'listener'))
from listener_fixture import create_listener, PROD, PRIVATE, LIB
if not __debug__ or len(sys.argv)!=4:
    raise SystemExit('usage: check_oracle.py FIXTURE_ELF BUSYBOX ORACLE_DIR')
elf,bb,oracle=[Path(f).resolve(strict=True) for f in sys.argv[1:]]
with tempfile.TemporaryDirectory(dir=HERE) as name:
    wd=Path(name)
    root=wd/'mock'
    root.mkdir()
    create_listener(root)
    create_health(root)
    for name in ['sh','grep','awk','cat','tr','sha256sum','readlink','cut']:
        (wd/name).symlink_to(bb)
    for name,pin in [('gate.sh','785817a6b4f4922e617c0b70e1362336ae850b6ea3fc756f1737ad8cac967128'),
                     ('health-read.sh','42b9f5bb2e958d00f44102e732f427a3baccbe962226c87775ae6eea7ef8cadc')]:
        raw=(oracle/name).read_bytes()
        assert hashlib.sha256(raw).hexdigest()==pin
        if name=='health-read.sh':
            # Only literal expected link text and maps. All actual reads stay in ./mock.
            for field in [PROD,PRIVATE,LIB]:
                expected=('./mock'+field).encode()
                assert raw.count(expected)==1
                raw=raw.replace(expected,field.encode())
        (wd/name).write_bytes(raw)
    for file,value in [('thermal','ready'),('smbd','2061 2062'),('revival-lab-smb','12345 12346')]:
        (root/'run'/file).write_text(value+'\n')
    def run(argv):
        return subprocess.run(argv,cwd=wd,input=b'1\n',capture_output=True,check=True,
                              timeout=8,env={'PATH':str(wd),'LC_ALL':'C'}).stdout
    with locked(root):
        health=run([elf,*args(root)])
        shell=run(['./sh','health-read.sh'])
        assert shell==health==f'a=407,1000 1 {digest(root)} passed,good,10 passed,good,20 obs=3210.50,-,0,0,0\n'.encode()
print('BusyBox oracle and C: same nominal reply, synthetic inputs')
