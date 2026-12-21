"""IRQ ABI check with an isolated synthetic proc tree."""
from pathlib import Path
import tempfile, subprocess, sys
base=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'listener'))
from listener_fixture import create_listener, process
from fixture import create_health, digest
if len(sys.argv)<2 or not __debug__:
    raise SystemExit('Pass compiler fixture command with absolute paths and assertions enabled')
with tempfile.TemporaryDirectory(dir=base) as tmp:
    root=Path(tmp)
    create_listener(root)
    create_health(root)
    process(root,408,'irq',408,1001,'/run/test/irq')
    (root/'proc/self').symlink_to('408')
    intr=root/'proc/interrupts'
    intr.write_text(' CPU0\n 30: 190 orion  11 Level     eth0\n')
    key=digest(root)
    def check(code,answer):
        cp=subprocess.run([*sys.argv[1:],'irq','30',key],input='1\n2\n',text=True,
                          capture_output=True,timeout=10,cwd=root)
        assert not cp.stderr and cp.returncode==code and cp.stdout=='a=408,1001 '+answer,cp
    check(0,''.join(f'{i} {key} obs=3210.50,190,0,0,0\n' for i in [1,2]))
    intr.unlink()
    check(1,'1 fail=interrupts,1\n')
print('IRQ channel PASS 2 cases on synthetic data')
