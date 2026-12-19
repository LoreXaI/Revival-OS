# SPDX-License-Identifier: GPL-2.0-only
"""Verifiche locali della propagazione, senza MMIO o dipendenze Ethernet."""

from hashlib import sha256
from itertools import product
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from irq import INTA, Route, intx_snapshot, orion_snapshot


class Snapshot(unittest.TestCase):
    def test_orion_bank(self):
        # PCIe, GE0, GE1 e SATA. Unmask e nuovi arrivi dopo la lettura
        # diventano visibili soltanto alla fotografia successiva.
        cause = (1 << 9) | (1 << 11) | (1 << 15)
        first = orion_snapshot(cause, ~(1 << 9))
        cause |= 1 << 21
        second = orion_snapshot(cause, cause)
        self.assertEqual(first, (15, 11))
        self.assertEqual(second, (21, 15, 11, 9))
        self.assertEqual(orion_snapshot(1 << 12, 0xFFFFFFFF, 32), (44,))

    def test_intx_bank(self):
        self.assertEqual(INTA, 0x01000000)
        self.assertEqual(intx_snapshot(0xFFFFFFFF, 0xFFFFFFFF), (0, 1, 2, 3))
        self.assertEqual(intx_snapshot(0xF0000000, 0xFFFFFFFF), ())
        self.assertEqual(intx_snapshot(0x0F000000, 0x0A000000), (1, 3))


class Delivery(unittest.TestCase):
    def test_level_rearm(self):
        for kind, hwirq, delay in (("pcie", 9, 3), ("soc", 21, 2)):
            r = Route(kind)
            self.assertEqual((r.hwirq, r.delay_us()), (hwirq, delay))
            self.assertIsNone(r.next_us())
            r.assert_irq(0)
            r.assert_irq(1)
            r.unmask(1)
            self.assertEqual(r.next_us(), delay)
            self.assertFalse(r.consume(delay - 1))
            self.assertTrue(r.consume(delay))
            self.assertFalse(r.consume(delay))
            self.assertEqual(r.next_us(), 2 * delay)
            self.assertTrue(r.consume(100))  # CPU occupata
            self.assertEqual((r.exceptions, r.actions), (2, 2))
            r.release(100)
            r.release(102)
            self.assertIsNone(r.next_us())

    def test_gates(self):
        r = Route("pcie")
        r.assert_irq(0)
        r.mask(1)
        self.assertFalse(r.consume(3))
        r.set_intx(4, False)
        r.unmask(5)
        self.assertIsNone(r.next_us())
        r.set_intx(6, True)
        self.assertEqual(r.next_us(), 9)
        self.assertTrue(r.consume(9))
        r.mask(9)
        r.release(10)
        r.unmask(11)
        self.assertIsNone(r.next_us())
        self.assertEqual(r.exceptions, 1)

    def test_stale_parent_and_bridge(self):
        for kind, expected in (("pcie", False), ("soc", True)):
            r = Route(kind, line_lag_us=4, orion_lag_us=5, cpu_us=3, bridge_us=0)
            r.assert_irq(0)
            self.assertTrue(r.consume(3))
            r.release(3)
            r.release(5)  # la linea scende comunque a 7
            self.assertTrue(r.consume(6))
            self.assertEqual(r.consume(9), expected)
            self.assertIsNone(r.next_us())  # il padre scende a 12
            self.assertFalse(r.consume(12))
            self.assertEqual((r.exceptions, r.actions), (3, 2 + expected))

    def test_release_and_reassert_during_tail(self):
        for lag1, lag2 in ((3, 0), (0, 3)):
            r = Route("pcie", line_lag_us=lag1, orion_lag_us=lag2)
            r.assert_irq(0)
            r.release(0)
            self.assertIsNone(r.next_us())
            r.assert_irq(2)
            self.assertTrue(r.consume(3))
            r.release(4)
            self.assertFalse(r.consume(20))
            self.assertIsNone(r.next_us())

    def test_held_parent_masked_child(self):
        r = Route("pcie", orion_lag_us=3)
        r.assert_irq(0)
        r.set_intx(1, False)
        self.assertEqual(r.next_us(), 3)
        self.assertFalse(r.consume(3))
        self.assertEqual((r.exceptions, r.actions), (1, 0))
        self.assertIsNone(r.next_us())

    def test_limits(self):
        for value in (True, -1, 0.1, 0):
            with self.assertRaises(ValueError):
                Route("pcie", cpu_us=value)
        with self.assertRaises(ValueError):
            Route("msi")
        r = Route("soc")
        with self.assertRaises(ValueError):
            r.set_intx(1, True)
        r.mask(2)
        with self.assertRaises(ValueError):
            r.consume(1)

    def test_matrix(self):
        # Due generazioni, tempi discreti. Per un intervallo alto [a,b),
        # la linea dura fino a b+L e Orion fino a b+L+O. Confronta la
        # scansione di tutti gli istanti con next_us() a salti.
        for kind, line, parent, gap in product(("pcie", "soc"), range(5),
                                               range(5), range(1, 11)):
            with self.subTest(kind=kind, line=line, parent=parent, gap=gap):
                r = Route(kind, line_lag_us=line, orion_lag_us=parent)
                spans = [(0, 5), (5 + gap, 11 + gap)]
                expected, observed = [], []
                due = None
                for t in range(40):
                    on = any(a <= t < b + line for a, b in spans)
                    active = any(a <= t < b + line + parent for a, b in spans)
                    # Nel modello la scadenza a t precede il nuovo arrivo a t.
                    if not active or (t == 5 + gap and line + parent == gap):
                        due = None
                    if active and due is None:
                        due = t + r.delay_us()
                    if due == t:
                        expected.append((t, kind == "soc" or on))
                        due = t + r.delay_us()
                for time, change in [(0, r.assert_irq), (5, r.release),
                                     (5 + gap, r.assert_irq), (11 + gap, r.release),
                                     (40, r.release)]:
                    while (next_us := r.next_us()) is not None and next_us < time:
                        observed.append((next_us, r.consume(next_us)))
                        self.assertLessEqual(len(observed), len(expected))
                    change(time)
                self.assertEqual(observed, expected)
                self.assertIsNone(r.next_us())
                self.assertEqual(r.exceptions, len(expected))
                self.assertEqual(r.actions, sum(ok for _, ok in expected))


# Prova opzionale. Si compilano i gestori senza modificare le loro istruzioni.
PREAMBLE = r"""
#include <assert.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
typedef uint32_t u32;
#define __exception_irq_entry
#define __fls(x) (31 - __builtin_clz(x))
#define BIT(x) (1u << (x))
#define PCI_NUM_INTX 4
#define dev_err_ratelimited(dev, ...) ((void)(dev), abort())
#include <stdlib.h>

struct pt_regs;
struct irq_domain_chip_generic { int num_chips; };
struct irq_domain { struct irq_domain_chip_generic *gc; };
struct irq_chip_generic { void *reg_base; unsigned irq_base; u32 mask_cache; };
struct irq_data { int masked; };
struct irq_desc { struct irq_data irq_data; };
struct irq_chip {
    void (*irq_mask)(struct irq_data *), (*irq_unmask)(struct irq_data *);
    void (*irq_ack)(struct irq_data *), (*irq_eoi)(struct irq_data *);
    void (*irq_mask_ack)(struct irq_data *);
};
struct device { int dummy; };
struct platform_device { struct device dev; };
struct mvebu_pcie { struct platform_device *pdev; };
struct mvebu_pcie_port { struct mvebu_pcie *pcie; struct irq_domain *intx_irq_domain; };
static struct irq_domain_chip_generic banks = {1};
static struct irq_domain root = {&banks}, children;
static struct irq_chip_generic gc;
static struct irq_desc desc;
static struct platform_device pdev;
static struct mvebu_pcie pcie = {&pdev};
static struct mvebu_pcie_port fake_port = {&pcie, &children};
static void mask(struct irq_data *d) { assert(!d->masked); d->masked = 1; }
static void unmask(struct irq_data *d) { assert(d->masked); d->masked = 0; }
static struct irq_chip fake_chip = {.irq_mask=mask, .irq_unmask=unmask};
#define irq_desc_get_chip(d) (&fake_chip)
#define irq_desc_get_handler_data(d) (&fake_port)
static struct irq_chip_generic *irq_get_domain_generic_chip(struct irq_domain *d, int base) {
    assert(d == &root && !base);
    return &gc;
}
static u32 cause, pins, enabled;
static unsigned root_reads, bridge_reads;
static u32 readl_relaxed(void *addr) {
    assert(addr == &cause && root_reads == 0);
    ++root_reads;
    return cause;
}
static u32 mvebu_readl(struct mvebu_pcie_port *p, unsigned off) {
    assert(desc.irq_data.masked && p == &fake_port);
    assert(off == (bridge_reads ? 0x1910 : 0x1900));
    return bridge_reads++ ? enabled : pins;
}
static int generic_handle_domain_irq(struct irq_domain *d, unsigned irq);
"""

MAIN = r"""
static int generic_handle_domain_irq(struct irq_domain *d, unsigned irq) {
    assert((d == &children) == desc.irq_data.masked);
    printf(" %u", irq);
    if (d == &root && irq == 9)
        mvebu_pcie_irq_handler(&desc);
    return 0;
}
int main(void) {
    orion_irq_domain = &root;
    gc.reg_base = &cause;
    while (scanf("%u %u %u %u", &cause, &gc.mask_cache, &pins, &enabled) == 4) {
        root_reads = bridge_reads = 0;
        orion_handle_irq(NULL);
        assert(!desc.irq_data.masked && root_reads == 1);
        assert(bridge_reads == ((cause & gc.mask_cache & BIT(9)) ? 2 : 0));
        putchar('\n');
    }
}
"""


@unittest.skipUnless(os.environ.get("TREE_R4"), "opzionale, richiede TREE_R4 e cc")
class Linux(unittest.TestCase):
    def test_handlers(self):
        tree = Path(os.environ["TREE_R4"])

        def extract(path, digest, *ranges):
            data = (tree / path).read_bytes()
            self.assertEqual(sha256(data).hexdigest(), digest, path)
            lines = data.decode().splitlines(keepends=True)
            return "".join("".join(lines[a-1:b]) for a, b in ranges)

        orion = extract("drivers/irqchip/irq-orion.c",
                        "460ec7925b98afd2204bb93d9ef9fbbd79186e59e32ed1a128d8ad58e8733fc6",
                        (23, 50))
        chain = extract("include/linux/irqchip/chained_irq.h",
                        "38e8d2de38349c7ed04c956388c75fbff559323e7632aa16d36e3ee3ac7ce8d8",
                        (16, 39))
        bridge = extract("drivers/pci/controller/pci-mvebu.c",
                         "c214d76c403debdf0f6151206eef31dc8e26239ba99b89bed6c83770c7840645",
                         (58, 60), (1093, 1117))
        vectors = [sum(1 << bit for bit, use in zip((9, 11, 15, 21), flags) if use)
                   for flags in product((False, True), repeat=4)]
        cases = list(product(vectors, vectors, range(16), range(16)))
        inputs = "".join(f"{c} {m} {p << 24} {u << 24}\n" for c, m, p, u in cases)
        with TemporaryDirectory() as tmp:
            binary = Path(tmp) / "irq"
            subprocess.run(["cc", "-std=gnu11", "-O1", "-Wall", "-Werror",
                            "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                            "-no-pie", "-x", "c", "-", "-o", binary],
                           input=PREAMBLE + orion + chain + bridge + MAIN, text=True,
                           check=True, timeout=30)
            rows = subprocess.run([binary], input=inputs, text=True, stdout=subprocess.PIPE,
                                  check=True, timeout=30).stdout.splitlines()
        self.assertEqual(len(rows), len(cases))
        for row, case in zip(rows, cases):
            c, m, p, u = case
            expected = orion_snapshot(c, m)
            if 9 in expected:  # tra questi quattro bit il 9 è sempre l'ultimo
                expected += intx_snapshot(p << 24, u << 24)
            self.assertEqual(tuple(map(int, row.split())), expected, case)


if __name__ == "__main__":
    unittest.main()
