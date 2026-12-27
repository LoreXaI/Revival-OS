# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind peer92 libbpf to one new private TAP using NAPI. Receiver only."""
from pathlib import Path
import subprocess
import sys

source=subprocess.check_output([sys.executable,'-B',Path(__file__).with_name('pack.py'),sys.argv[1]],text=True)
for old,new in (("choices=['eno1', 'qk92']", "choices=['qk93']"),
                ("tap = args.interface == 'qk92'","tap = True"),
                ("args.port not in range(10005,10009)","args.port != 445"),
                ("'raw_tp/netif_receive_skb_entry' if tap else ",""),
                ("set(programs)!=packet|timers and (tap or set(programs)!=packet)","set(programs)!=packet")):
    if source.count(old)!=1:
        raise ValueError('source drift')
    source=source.replace(old,new)
print(source,end='')
