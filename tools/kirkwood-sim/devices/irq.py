# SPDX-License-Identifier: GPL-2.0-only
"""Linee a livello del TS-419P+, un percorso indipendente per istanza.

Adattamento di propagate, settle e dispatch dal banco Ethernet propagation.c
(Revival OS, 3d40776c54bf49a00fc706f52dc1fc9c4d3e793c). Fonti e limiti in irq.md.
"""

from __future__ import annotations

INTA = 1 << 24


def orion_snapshot(cause: int, mask_cache: int, base: int = 0) -> tuple[int, ...]:
    """Una banca di 32 bit. Come orion_handle_irq, serve prima il bit più alto."""
    pending = cause & mask_cache & 0xFFFFFFFF
    selected = []
    while pending:
        bit = pending.bit_length() - 1
        selected.append(base + bit)
        pending ^= 1 << bit
    return tuple(selected)


def intx_snapshot(cause: int, unmask: int) -> tuple[int, ...]:
    """Ordine di mvebu_pcie_irq_handler, dal figlio INTA a INTD."""
    status = cause & unmask
    return tuple(i for i in range(4) if status & (INTA << i))


def _us(value: int) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("tempo intero non negativo richiesto")
    return value


class _Level:
    """propagate() del banco ETH con scadenza assoluta al posto dei tick."""

    def __init__(self, lag_us: int):
        self.lag = _us(lag_us)
        self.until: int | None = 0  # None se pilotato, altrimenti fine esclusiva

    def drive(self, now: int, high: bool) -> None:
        if high:
            self.until = None
        elif self.until is None:
            self.until = now + self.lag

    def high(self, now: int) -> bool:
        return self.until is None or now < self.until


class Route:
    """Il chiamante pilota il livello periferico già filtrato dalle maschere SATA."""

    def __init__(self, kind: str, *, line_lag_us: int = 0, orion_lag_us: int = 0,
                 cpu_us: int = 2, bridge_us: int = 1):
        if kind not in ("pcie", "soc"):
            raise ValueError("percorso ammesso pcie o soc")
        if not _us(cpu_us):
            raise ValueError("il ritardo CPU deve essere positivo")
        self.kind = kind
        self.hwirq = 9 if kind == "pcie" else 21
        self._bit = 1 << self.hwirq
        self._mask_cache = self._bit
        self._intx_unmask = INTA if kind == "pcie" else 0
        self._line = _Level(line_lag_us)
        self._orion = _Level(orion_lag_us)
        self._delay = cpu_us + _us(bridge_us) * (kind == "pcie")
        self._now = 0
        self._due: int | None = None
        self.exceptions = 0
        self.actions = 0

    def delay_us(self) -> int:
        return self._delay

    def _advance(self, now: int) -> None:
        if _us(now) < self._now:
            raise ValueError("il tempo non può retrocedere")
        self._now = now
        # Anche saltando molti tick si conserva il vero istante di discesa.
        end = self._line.until
        if end is not None and end <= now:
            self._orion.drive(end, False)
        if not self._orion.high(now):
            self._due = None

    def _settle(self) -> None:
        enabled = self.kind == "soc" or bool(self._intx_unmask & INTA)
        active = self._line.high(self._now) and enabled
        self._orion.drive(self._now, active)
        if not self._mask_cache or not self._orion.high(self._now):
            self._due = None
        elif self._due is None:
            self._due = self._now + self._delay

    def assert_irq(self, now_us: int) -> None:
        self._advance(now_us)
        self._line.drive(now_us, True)
        self._settle()

    def release(self, now_us: int) -> None:
        self._advance(now_us)
        self._line.drive(now_us, False)
        self._settle()

    def mask(self, now_us: int) -> None:
        self._advance(now_us)
        self._mask_cache &= ~self._bit
        self._settle()

    def unmask(self, now_us: int) -> None:
        self._advance(now_us)
        self._mask_cache |= self._bit
        self._settle()

    def set_intx(self, now_us: int, enabled: bool) -> None:
        """Modifica l'abilitazione del figlio INTA indipendentemente da Orion."""
        if self.kind != "pcie":
            raise ValueError("il SATA integrato non passa per INTx")
        self._advance(now_us)
        self._intx_unmask = INTA if enabled else 0
        self._settle()

    def next_us(self) -> int | None:
        """Prossimo ingresso CPU possibile, salvo cambiamenti nel frattempo."""
        if self._due is None:
            return None
        when = max(self._due, self._now)
        # Una linea che scende non lascia eventi in coda. Se l'uscita
        # del primo stadio è ancora alta, prevedi anche la coda del secondo.
        end = self._line.until
        if self._orion.until is None and end is not None:
            if when >= end + self._orion.lag:
                return None
        return when if self._orion.high(when) else None

    def consume(self, now_us: int) -> bool:
        """Un ingresso al massimo. True indica dispatch all'azione, esito ignoto."""
        self._advance(now_us)
        if self.next_us() != now_us:
            return False
        cause = self._bit if self._orion.high(now_us) else 0
        if self.hwirq not in orion_snapshot(cause, self._mask_cache):
            return False
        self.exceptions += 1
        self.mask(now_us)
        selected = True
        if self.kind == "pcie":
            intx = INTA if self._line.high(now_us) else 0
            selected = 0 in intx_snapshot(intx, self._intx_unmask)
        self.actions += int(selected)
        # Se il livello persiste, il riarmo consente una nuova eccezione.
        self.unmask(now_us)
        return selected
