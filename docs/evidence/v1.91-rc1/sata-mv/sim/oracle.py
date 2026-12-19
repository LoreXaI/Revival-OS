#!/usr/bin/env python3
"""Confronta il modello EDMA con estratti verificati di Linux 6.12.119 r4."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
DRIVER = "drivers/ata/sata_mv.c"
HASHES = {
    DRIVER: "a66456a982c5907c7fb01edac26da8555cdc0bf0c3777ccac7eb7183540f8577",
    "drivers/ata/libata-core.c": "b6e4274855d9d435e3d67d27e3fb0822b80a824032b688ae34900afc0948d3f5",
    "drivers/ata/libata-sata.c": "898a8b83940b995cd8a61e661d580249282f9187a46e71d86b5a58c3f7407625",
    "include/linux/libata.h": "2afe502e2a78a017e04b0414d2eacbb99adcd80e818356dd724bc7ccabc86f29",
    "include/linux/ata.h": "761fdc9839cdf7f69cabc3a5e9c797197fba49c26737678df39eed06976f071e",
}


def extract(tree, tmp):
    lines = {}
    for path, digest in HASHES.items():
        data = (tree / path).read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"SHA-256 diverso da r4 per {path}")
        lines[path] = data.decode().splitlines(keepends=True)

    def fragment(path, first, last):
        return f'#line {first} "{path}"\n' + ''.join(lines[path][first-1:last])

    (tmp / "defs.h").write_text(fragment(DRIVER, 86, 574)
                                + 'enum {\n' + fragment("include/linux/ata.h", 163, 170) + '};\n')
    # Numeri di riga inclusivi del solo sorgente verificato. Nessuna riscrittura.
    ranges = [
        (636, 640),    # prototipi EDMA e PMP
        (829, 880), (889, 899), (915, 1218),  # registri, maschere, start/stop
        (1387, 1628),  # defer, configurazione, LED
        (1750, 1785), (2100, 2158), (2298, 2385),  # ePRD, prep, issue
        (2737, 2912), (2968, 3002), (3559, 3571),  # CRPB, IRQ, PMP
    ]
    (tmp / "driver.h").write_text(
        fragment("include/linux/libata.h", 1509, 1517)
        + fragment("include/linux/libata.h", 1912, 1919)
        + fragment("drivers/ata/libata-core.c", 5049, 5060)
        + fragment("drivers/ata/libata-sata.c", 757, 796)
        + ''.join(fragment(DRIVER, a, b) for a, b in ranges))


def build(tree, tmp):
    extract(tree, tmp)
    binary = tmp / "oracle"
    subprocess.run(["cc", "-std=gnu11", "-O1", "-fno-strict-aliasing", "-Wall", "-Werror",
                    "-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-no-pie",
                    "-I", tmp, HERE / "oracle.c", "-o", binary], check=True, timeout=60)
    return binary


def cases():
    """Un solo HC. Cause esplicite per gli ingressi IRQ condivisi e spurii."""
    for n in (2, 4):
        for count, usecs in [(0, 0), (0, 5), (1, 0), (1, 1), (255, 111848),
                             (256, 111849), (4, 28633116), (2**31 - 1, 2**31 - 1)]:
            yield 'N', n, count, usecs
            for main in (0, 1 << 20, 0xffffffff, 0x100, 2):
                yield 'Q', main, 0x111, 0

        for count in (0, 2, 255):
            # Ogni sottoinsieme non vuoto di porte, con lotti anche superiori a mezzo anello.
            for bits in range(1, 1 << n):
                yield 'N', n, count, 10
                selected = [p for p in range(n) if bits & (1 << p)]
                for depth in (1, 2, 7, 24, 31, 31, 3):
                    for tag in range(depth):
                        for p in selected:
                            yield 'I', p, tag, 0
                    for tag in reversed(range(depth)):
                        for p in selected:
                            yield 'P', p, tag, 0x50
                    yield 'Q', None, None, 0

            # Riutilizzo del tag appena completato mentre altri rimangono attivi.
            yield 'N', n, count, 10
            for tag in (0, 15, 30):
                yield 'I', 0, tag, 0
            yield 'P', 0, 15, 0x50
            yield 'Q', None, None, 0
            yield 'I', 0, 15, 0
            for tag in (30, 0, 15):
                yield 'P', 0, tag, 0x50
            yield 'Q', None, None, 0

            # Stato delle maschere durante polling e ritorno a NCQ.
            yield 'N', n, count, 10
            for p in range(n):
                yield 'A', p, p % 2, 0
                yield 'Q', 2 << (2*p), 1 << p, 0
                yield 'A', p, 1 - p % 2, 0
            for p in range(n):
                yield 'I', p, 30, 0
                yield 'P', p, 30, 0x50
            yield 'Q', None, None, 0

        # Dopo MAIN, ACK o RSP_IN. Arrivo sulla stessa porta o sulla vicina.
        for inject in range(1, 7):
            yield 'N', n, 0, 0
            yield 'I', 0, 1, 0
            yield 'I', (inject - 1) // 3, 7, 0
            yield 'P', 0, 1, 0x50
            yield 'Q', None, None, inject
            yield 'Q', None, None, 0

        # Una risposta in errore viene consumata e resta fuori dai successi.
        # Si osserva lo stato prima dell'eventuale IRQ di errore.
        for status in (0x01, 0x08, 0x20, 0x80, 0xff):
            yield 'N', n, 0, 0
            for tag in (5, 6):
                yield 'I', 0, tag, 0
            yield 'P', 0, 6, status
            yield 'P', 0, 5, 0x50
            yield 'Q', 2, 1, 0


def replay(events):
    from edma import Controller

    for op, a, b, c in events:
        if op == 'N':
            ctrl = Controller("pcie" if a == 4 else "soc", b, c)
        before = ctrl.reads, ctrl.writes
        handled = ack = 0
        transition = op == 'A' or (op == 'I' and ctrl.ports[a].mode == 'idle')
        if op == 'I':
            ctrl.issue(a, b, write=bool(b % 2))
        elif op == 'P':
            ctrl.post(a, b, ok=c == 0x50)
        elif op == 'A':
            ctrl.admin(a, 'smart' if b else 'flush')
            ctrl.finish_admin(a)
        elif op == 'Q':
            if a is None:
                a, b = ctrl.main, ctrl.hc
            else:
                ctrl.main, ctrl.hc = a, b

            def late(event, device, port):
                if event == ('main', 'ack', 'index')[(c - 1) % 3] and port in (None, 0):
                    device.post((c - 1) // 3, 7)

            handled = int(ctrl.irq(hook=late if c else None))
            if handled:
                ack = ctrl.last_ack
        ctrl.verify()
        state = dict(sw_mask=ctrl.sw_mask, hw_mask=ctrl.hw_mask, count=ctrl.count, clks=ctrl.clks,
                     reads=ctrl.reads - before[0], writes=ctrl.writes - before[1],
                     ack=ack, handled=handled, errors=0, hc=ctrl.hc if op == 'Q' else None)
        if transition:
            # last_ack descrive solo gli IRQ. L'ACK di servizio si controlla in C.
            state['ack'] = None
        for p, port in enumerate(ctrl.ports):
            for name in ('req_in', 'req_out', 'rsp_in', 'rsp_out', 'active'):
                state[f'{p}.{name}'] = getattr(port, name)
        state['edma'] = sum(1 << p for p, port in enumerate(ctrl.ports) if port.mode == 'ncq')
        yield f"{op} {a} {b} {c}\n", state


def compare(rows, output):
    totals = {}
    transition_mmio = {}
    for step, ((cmd, state), line) in enumerate(zip(rows, output.splitlines(), strict=True)):
        op = cmd[0]
        if op == 'N':
            kind = 'pcie' if cmd[2] == '4' else 'soc'
        obs = dict(zip(state, map(int, line.split()), strict=True))
        for name, value in state.items():
            if value is not None and value != obs[name]:
                raise ValueError(f"{kind} #{step} {cmd.strip()} {name} Python={value} C={obs[name]}")
        if state['ack'] is None:
            op = 'restart_issue' if op == 'I' else 'admin'
            key = f"{kind}_{op}_{obs['reads']}R_{obs['writes']}W"
            transition_mmio[key] = transition_mmio.get(key, 0) + 1
        totals[op] = totals.get(op, 0) + 1
    return totals, transition_mmio


def run(tree):
    rows = list(replay(cases()))
    inputs = ''.join(cmd for cmd, _ in rows)
    with tempfile.TemporaryDirectory() as work:
        binary = build(tree, Path(work))
        # Nessuna allocazione dinamica nel banco. LSan è incompatibile con ptrace.
        def execute(data, *flags):
            return subprocess.check_output([binary, *flags], input=data, text=True, timeout=30,
                                           env=dict(os.environ, ASAN_OPTIONS="detect_leaks=0"))

        output = execute(inputs)
        # Una risposta della porta zero basta per osservare entrambe le manomissioni.
        probe = list(replay([('N', 4, 0, 0), ('I', 0, 1, 0), ('P', 0, 1, 80), ('Q', None, None, 0)]))
        data = ''.join(cmd for cmd, _ in probe)
        compare(probe, execute(data))
        controls = {'bad_ack': 'ack', 'lost_read': 'reads'}
        for fault, field in controls.items():
            try:
                compare(probe, execute(data, fault))
            except ValueError as exc:
                if f" {field} Python=" not in str(exc):
                    raise
            else:
                raise ValueError(f"Controllo negativo inefficace: {fault}")
    totals, mmio = compare(rows, output)
    return dict(kernel="6.12.119", sha256=HASHES, steps=len(rows), operations=totals,
                negative_controls=controls, admin_mmio=mmio, flags_checked_c_only=2 * 65536,
                input_sha256=hashlib.sha256(inputs.encode()).hexdigest(),
                output_sha256=hashlib.sha256(output.encode()).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tree", type=Path, help="albero sorgente Linux r4")
    print(json.dumps(run(parser.parse_args().tree), indent=2, sort_keys=True))
