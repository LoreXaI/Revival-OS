#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Print a disposable observer-cycle script to stdout. Never modify originals."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent

def overlay(tls, policy, mode):
    line = 'web_load_autonomous_store "$store" || fail 4 legacy_identity\n'
    if tls.count(line) != 1:
        raise ValueError('observer entrypoint drift')
    if mode == 'shell':
        return tls
    if mode == 'c':
        code = (HERE / 'observer-store.sh').read_text()
    elif mode == 'stat':
        store = policy[policy.index('web_saved_listener() {'):policy.index('web_autonomous_store() {')]
        if store.count('private_observer_file') != 3:
            raise ValueError('observer files drift')
        code = (store.replace('web_saved_listener', 'observer_saved_listener')
                     .replace('web_load_autonomous_store', 'observer_store_load')
                     .replace('private_observer_file', 'observer_file_stat'))
        code += (HERE / 'observer-stat.sh').read_text()
    else:
        raise ValueError('choose shell, stat or c')
    return tls.replace(line, code)

if __name__ == '__main__':
    tls, policy, mode = sys.argv[1:]
    sys.stdout.write(overlay(Path(tls).read_text(), Path(policy).read_text(), mode))
