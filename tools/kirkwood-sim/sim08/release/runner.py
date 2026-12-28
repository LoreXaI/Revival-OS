"""Private B05 adapter. Synthetic guest files only. No host drives."""

import sys
from pathlib import Path

from sim08 import guest

HERE = Path(__file__).parent
BASE_COMPOSE = guest.compose


def compose(src, mixed):
    original = BASE_COMPOSE(src)
    if not mixed:
        return original
    before = "        if capture:\n            vm.sh('exec 8<>"
    start = '"/sync_action && sleep "+str(lead//1000)'
    after = "        assert not r.returncode, (r.returncode,r.stderr[-250:])"
    for marker in (before, start, after):
        if original.count(marker) != 1:
            raise ValueError(marker)
    # First create distinct files in the disposable ext4 mount. Generate
    # expected data independently from the writes within the timed window.
    original = original.replace(
        before,
        """        vm.sh('dd if=/dev/urandom of=/run/unit bs=4096 count=1 2>/dev/null && '+
              'for n in $(seq 128); do cat /run/unit; done >/run/expect && '+
              'dd if=/dev/zero of=../exercise bs=4096 count=128 2>/dev/null && sync')
        vm.sh('writer08() { for n in $(seq 0 127); do cat /proc/uptime; '+
              'dd if=/run/unit of=../exercise bs=4096 seek=$n count=1 conv=fsync,notrunc 2>/run/werr || return 1; '+
              'done; cat /proc/uptime; echo COMPLETE; }')
"""
        + before,
    )
    original = original.replace(
        start,
        '"/sync_action && ( writer08 >/run/wtimes 2>&1 & ) && sleep "+str(lead//1000)',
    )
    original = original.replace(
        after,
        """        report=vm.sh('cat /run/wtimes; cat /run/werr')
        (evidence/'writes').write_text(report)
        vm.sh('grep -q ^COMPLETE /run/wtimes && cmp ../exercise /run/expect && rm ../exercise && sync')
"""
        + after,
    )
    return original


def main():
    if len(sys.argv) != 5 or sys.argv[4] not in ("mixed", "ram"):
        raise ValueError("OUT early|late IMAGE mixed|ram")
    mixed = sys.argv.pop() == "mixed"
    # Process-local bindings keep the verified runner, its kernel pins
    # and scopes separate from the archived SIM-08 run.
    guest.HERE = HERE
    guest.compose = lambda source: compose(source, mixed)
    previous = guest.cmd
    guest.cmd = lambda mask, port, count, ms: previous(
        mask, port, 65535 if mask else count, ms
    )
    guest.main()


if __name__ == "__main__":
    main()
