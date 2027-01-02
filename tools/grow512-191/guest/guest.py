"""Re-use READ-03's isolated ARM926 fixture. No physical target or networking."""
import hashlib
import os
from pathlib import Path
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OLD = ROOT/'out/worktrees/raid1-read-03/tools/raid1-read-03'
PINS = {
    'guest.py':'3675311ab965cb622fd2b1f69fb75f642c05cb81104247569a0a51682bcf39c9',
    'run.sh':'d0b5cea83f95a6955f0eb0291750f6124008b082d782901bf51f9e1d8b77ac17',
    'probe.c':'11d0d422e095ab82fcce686985fee69aa980753dc22f7f707f95ebefd12e52a3',
    'stress.inc':'04e4ff2d6349e54af1a6e3bb89b5701eafa13ba0051d96b485198f1054850b71',
    'stress.sh':'429cff18719495954365186d498cc2fa595dc5fdf1c87c8948a9cf3d5fb49823'
}

def run(kernel, dest, suite):
    if not __debug__ or suite not in ('ref','trial','stress','severe'):
        raise ValueError('require active assertions and isolated guest suite')
    for key, pin in PINS.items():
        assert hashlib.sha256((OLD/key).read_bytes()).hexdigest() == pin
    os.environ['R'] = str(ROOT)
    os.umask(0o077)
    script = (OLD/'guest.py').read_text().replace('c/combined-8/candidate.ext4',
        'a/rc2/release/candidate.ext4').replace(
        '464d73db847e8dc7cf052d7cfb195f2ac49827eff6c28b15b79bf20a881fdd4a',
        '67d1d758be6438b27b4cd1c7557769adea70c3e721fdeed8bbe7e27ac8203bfa')
    base = (OLD/'probe.c').read_text()
    probe = base[:base.index('static unsigned buf')] + 'static unsigned buf[COUNT], ref[COUNT];\n'
    probe += base[base.index('static void fill'):base.index('static ssize_t cmd')]
    probe += base[base.index('static void chunk'):base.index('static void scan')]
    local = ['0 128 270336 128','0 128 16384 64','0 128 16576 64','0 128 16704 64']
    runner = (OLD/'run.sh').read_text()
    if suite == 'stress':
        local = ['0 128 1 128','0 128 2 128','0 128 3 128']
        steps = (OLD/'stress.sh').read_text().replace('local 4','local 0')
        runner = runner[:runner.index('@LOCAL@')]+steps+'\n'+runner[runner.index('echo "$old" >'):]
        nfs = []
        stress = (OLD/'stress.inc').read_text()
        probe += stress[:stress.index('static void stress')]
        probe += stress[stress.index('static void fault'):stress.index('    OK(cmd(4,fd)==8);\n    OK(pread')].replace(
            'void fault(void)', 'void inject(int fd)')+'}\n'
    elif suite == 'severe':
        local = ['0 128 2 128']
        nfs = []
        vm = "grep -E '^(pgscan_kswapd|pgscan_direct|oom_kill) ' /proc/vmstat"
        runner = runner[:runner.index('@LOCAL@')]+vm+'\n@LOCAL@\n'+vm+'\n'+runner[runner.index('echo "$old" >'):]
        probe += 'static void inject(int fd) { (void)fd; abort(); }\n'
    else:
        nfs = ['0 128 270336 128']
        probe += 'static void inject(int fd) { (void)fd; abort(); }\n'
        local += ['0 128 4 128']
        if suite == 'trial':
            local += ['0 128 5 128','0 64 6 128']
    # Read the profile from the guest build, independently of the caller's environment.
    phase = Path(kernel).parent / 'e256.sha256'
    bound = 160
    if phase.exists():
        assert phase.read_text().split()[0] == '8613ab9758b9ad1a82442fd40146c19b71ecc2bf10493716c92e4bbd4ccf6d1c'
        bound = 192
    probe += f'#define GROW_BOUND {bound}\n'
    probe += '#define GROW '+str(int(suite!='ref'))+'\n'+(HERE/'resident.inc').read_text()
    if suite == 'severe':
        probe = probe.replace('bytes=218*M','bytes=228*M')
    script = script.replace('local=[dose(i) for i in [3,4]]','local='+repr(local))
    script = script.replace('nfs=[dose(i) for i in [4,3]]','nfs='+repr(nfs))
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        t = Path(temp)
        for name, text in [('guest.py',script),('probe.c',probe),('run.sh',runner)]:
            (t/name).write_text(text)
        runpy.run_path(str(t/'guest.py'))['stage'](kernel, dest, 'long')

if __name__ == '__main__':
    run(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3])
