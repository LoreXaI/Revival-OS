# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic cf20505 arm. Reuse integrated.compose on disposable QK fixture copies."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import FunctionType
import argparse

import integrated
from sync_trial import HEALTH, TRACE, sub
import trial

PREVIOUS = {
    "/usr/lib/revival/storage-protection.sh": "bfaabcb60e95c4ea61991155e88d273bf75a08306506f2fa0cfeb6613d639150",
    "/usr/libexec/revival/config/adapters/storage-protection": "d03717e8819fabfc391b916dcc71813f732fd4030112881e476bd5f1bb6eb396",
    "/usr/libexec/revival/storage-protection": "39a940105c8db8aafb4337e63307587f78d598f053d9cda40fe7b7f839b41e62",
    "/usr/libexec/revival/storage-protection-actions": "df69c22337c2c31863ca8baaf75d3935e8f73b60b26064f37eb3669f4f5ab8cb",
    "/usr/libexec/revival/storage-raid-boot": "b3799257eacb751d0947be37627ab86d15d0b8ca31ebfd18b4b1c57eba69d25c",
    "/usr/sbin/revival-orderly-power": "18753b1c5afacf9f4cfa84dcf00b77c107c044d762002b7d1cdaa609bb6e427d",
    "/usr/sbin/revival-storage-events": "fe74831f2ccfb47e7d273a1cb74d11ac530846dcaacc6dab91dfe7479d48c65a",
    "/usr/sbin/revival-storage-health": "333a05ce860a708a4bd356a1cfa37603a4183e38e2b55f35f6883f5e344916b9",
    "/usr/sbin/revival-supervise": "a55f6a736e597e42ed517be0936648b641482f409659c24f61f6f234f29feb43"
}


def instrument(text):
    """Preserve stock lock commands, silent exit status and child evaluation."""
    if trial.digest(text.encode()) != PREVIOUS[HEALTH]:
        raise ValueError("unexpected cf20505 sampler")
    text = sub(text, "flock -n 8 || exit 0", TRACE + """request=$action
trace begin
flock -n 8 || { code=$?; trace lock8 "$code"; exit 0; }""")
    text = sub(text, '[ ! -e "$runtime/stopping" ] || exit 0',
               '[ ! -e "$runtime/stopping" ] || { trace stopping; exit 0; }')
    text = sub(text, "flock -n 9 || exit 0", """flock -n 9 || { code=$?; trace lock9 "$code"; exit 0; }
trace admitted""")
    for kind, args in (("power", '"$dev/$name"'), ("smart", '-H -A -l error -l selftest "$dev/$name"')):
        old = 'output=$(storage_smart ' + args + ' 2>&1) || status=$?'
        text = sub(text, old, old + '\n                trace ' + kind + ' "$role" "$status"')
    text = sub(text, '    fan_temp=$temperature',
               '    trace disk "$role" "$power" "$sample_json" "$refresh"\n    fan_temp=$temperature')
    # The three publications have finished, the locks are now closed. A
    # concurrent producer can supersede this generation before evaluate.
    text = sub(text, 'exec 8>&- 9>&-', 'exec 8>&- 9>&-\ntrace published "$uptime"')
    return sub(text, "    /usr/libexec/revival/storage-protection evaluate >/dev/null 2>&1 || :\nfi",
               """    /usr/libexec/revival/storage-protection evaluate >/dev/null 2>&1 &&
        trace eval_return 0 || trace eval_return "$?"
else
    trace no_call
fi""")


def compose(folder, base, profile):
    """Pass the same trial.prepare ref directory as to integrated.compose."""
    folder, base = Path(folder).resolve(), Path(base).resolve()
    if profile not in integrated.PROFILES or folder.exists():
        raise ValueError("profile or destination")
    # Keep a private function namespace, even with multiple parallel arms.
    compose_stock = FunctionType(integrated.compose.__code__,
                                dict(integrated.compose.__globals__, instrument=instrument))
    with TemporaryDirectory(dir=folder.parent) as tmp:
        source = Path(tmp)
        for path, dest in {**integrated.FILES, integrated.EVALUATOR: "eval-elf"}.items():
            data = trial.read(base/"base.ext4", path)
            if trial.digest(data) != PREVIOUS[path]:
                raise ValueError("wrong stock input: " + path)
            target = source / dest
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        compose_stock(folder, base, profile, source, source/"eval-elf")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("base", type=Path)
    parser.add_argument("profile", choices=integrated.PROFILES)
    args = parser.parse_args()
    compose(args.folder, args.base, args.profile)
