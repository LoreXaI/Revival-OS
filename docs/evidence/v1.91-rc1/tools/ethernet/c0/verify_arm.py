#!/usr/bin/env python3
"""Replay existing Buildroot compiler invocations without rebuilding a kernel."""
import difflib
import json
from pathlib import Path
import shlex
import subprocess

from overlay import CONFIG, MMIO, HASHES, FIELDS

DRIVER = Path('drivers/net/ethernet/marvell/mv643xx_eth.c')
OBJECT = DRIVER.with_suffix('.o')
COMMAND = OBJECT.with_name('.'+OBJECT.name+'.cmd')


def compiler_command(build, source, output, enabled=False, mmio=False):
    first = (build/COMMAND).read_text().splitlines()[0]
    argv = shlex.split(first.split(' := ', 1)[1])
    assert argv[-1].endswith(str(DRIVER))
    assert argv[-4:-1] == ['-c', '-o', str(OBJECT)], argv[-4:]
    argv = [arg for arg in argv[:-4] if not arg.startswith('-Wp,-MMD,')]
    argv.append("-Werror")
    if enabled:
        argv.append(f'-D{CONFIG}=1')
    if mmio:
        assert enabled
        argv.append(f'-D{MMIO}=1')
    return argv + ['-c', '-o', str(output), str(source)]


def track_original_locations(original, generated, destination):
    old = original.read_text().splitlines(keepends=True)
    new = generated.read_text().splitlines(keepends=True)
    aligned = []
    filename = json.dumps(str(original))
    for op, old_start, old_end, new_start, new_end in difflib.SequenceMatcher(
        a=old, b=new, autojunk=False
    ).get_opcodes():
        if op == 'equal':
            aligned.append(f'#line {old_start + 1} {filename}\n')
        aligned.extend(new[new_start:new_end])
    destination.write_text(''.join(aligned))


def verify_all(tmp, build, netpoll):
    config = (build/".config").read_text().splitlines()
    if not {"CONFIG_ARM=y", "CONFIG_MV643XX_ETH=y"} <= set(config):
        raise ValueError("expected ARM with built-in mv643xx_eth")
    for option in ("NETPOLL", "NET_POLL_CONTROLLER"):
        if (f"CONFIG_{option}=y" in config) != netpoll:
            raise ValueError(f"unexpected {option} setting")
    mode = "netpoll" if netpoll else "normal"
    root = tmp/"verification"/mode
    root.mkdir(exist_ok=True, parents=True)
    for variant in HASHES:
        original = tmp/"original"/variant/DRIVER.name
        baseline = root / f"{variant}-original.o"
        off = root / f"{variant}-off.o"
        on = root / f"{variant}-on.o"
        sampled = root / f"{variant}-mmio.o"
        src = tmp / variant / DRIVER.name
        tracked = root / variant / DRIVER.name
        tracked.parent.mkdir(exist_ok=True)
        track_original_locations(original,src,tracked)
        cases = ((original, baseline, False, False), (tracked, off, False, False),
                 (src, on, True, False), (src, sampled, True, True))
        for input_file, output_file, enabled, mmio in cases:
            cmd = compiler_command(build, input_file, output_file, enabled, mmio)
            subprocess.run(cmd, cwd=build, check=True)
        off_data = off.read_bytes()
        on_data = on.read_bytes()
        mmio_data = sampled.read_bytes()
        for symbol in (("c0_"+f).encode() for f in FIELDS):
            assert symbol not in off_data, symbol
            assert symbol in on_data and symbol in mmio_data, symbol
        if off_data != baseline.read_bytes():
            raise AssertionError(f"{mode}/{variant}: objects differ after normalizing locations")
        print(f"{mode}/{variant}: original/off/base/snapshot compile, normalized OFF object identical",
              flush=True)
