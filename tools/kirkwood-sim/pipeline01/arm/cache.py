# SPDX-License-Identifier: GPL-3.0-or-later
"""One additional ARM926 boot with the unmodified reference guest kernel."""
from pathlib import Path
import sys
from . import guest

HERE = Path(__file__).parent
PREP = '''
for shape in "0 0" "32 4096" "128 4096" "32 4352" "128 4352"; do
    for request in 128 256; do
        sync
        echo 3 >/proc/sys/vm/drop_caches
        grep -qx 128 "$ra"
        echo "BEGIN $shape $request"
        /mnt/probe prepare $shape warm
        dmesg -c | grep -E 'BUG:|WARNING: CPU:|Oops:|Call trace:' || :
        /mnt/probe drain "$request"
        dmesg -c | grep -E 'PLX |BUG:|WARNING: CPU:|Oops:|Call trace:'
        echo "END $shape $request"
    done
done
echo "$old" > "$ra"
test "$(cat "$ra")" = "$old"
sync
umount "$data"
mount -o ro,noload "$dev" "$data"
echo PASS-CACHE
return 0
'''


def run(root, build, dest):
    dest.mkdir(mode=0o700,parents=True)
    c = (HERE/'probe.c').read_text()
    c = c.replace('int main(', (HERE/'cache.inc').read_text() + '\nint main(')
    c = c.replace('CHECK(argc == 3);','if (argc == 5) return prepare(atoi(argv[2]),atoi(argv[3]));\n\tCHECK(argc == 3);')
    (dest/'probe.c').write_text(c)
    guest.HERE = dest
    guest.DOSES = guest.DOSES.split('run_dose()')[0] + PREP
    guest.run(root,build,dest/'run',False)


if __name__ == '__main__':
    run(*(Path(p).resolve() for p in sys.argv[1:]))
