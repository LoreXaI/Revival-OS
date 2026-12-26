"""Generate an ARM fixture for the actual T0 and F2.5 selectors, without a NIC."""
import hashlib
from pathlib import Path
import subprocess
import sys

DRIVER = '65ccd2cbd5bde7b9ae17bfcb160a3482a218e1ab2769b0f8648091bee2a9726b'
HERE = Path(__file__).resolve().parent


def generate(driver):
    data = driver.read_bytes()
    if hashlib.sha256(data).hexdigest() != DRIVER:
        raise ValueError('expected assembled F2.5 v2 driver')
    source = data.decode()
    begin = source.index('static inline struct t0_bank *t0_match(')
    end = source.index('#define T0_ADD(', begin)
    harness = HERE.parent / 'f25' / 'arm' / 'harness.py'
    unit = subprocess.check_output([sys.executable, '-B', harness, driver], text=True)
    prefix, core = '#include "shim.h"\n', '#include "exercise.h"\n'
    if not unit.startswith(prefix) or not unit.endswith(core):
        raise ValueError('unexpected harness')
    # The original UP fixture always returns true for net_eq. Leave it intact.
    print(prefix)
    print('''#undef net_eq
static int init_net, lab_net;
static const int *device_ns, *socket_ns;
#define net_eq(a,b) ((a)==(b))
#define dev_net(dev) device_ns
#define sock_net(sk) socket_ns''')
    print(unit[len(prefix):-len(core)])
    print(source[begin:end])
    print('#define main original_main')
    print(core)
    print('#undef main')
    print((HERE / 'selectors.inc').read_text())


if __name__ == '__main__':
    generate(Path(sys.argv[1]))
