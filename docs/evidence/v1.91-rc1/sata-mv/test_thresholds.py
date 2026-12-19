#!/usr/bin/env python3
"""Prova le funzioni IRQ dei due sorgenti Linux con registri in RAM."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import tempfile


VERSIONS = {
    "a66456a982c5907c7fb01edac26da8555cdc0bf0c3777ccac7eb7183540f8577": "6.12.119",
    "a7c5769e144e0f473da0a2b2c978f5cae34efae56779954ed2a34fa296c0a3ff": "6.18.68",
}

STUBS = """
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef uint32_t u32;
_Static_assert(sizeof(unsigned int) == 4, "unsigned int a 32 bit");
#define __iomem
#define IS_GEN_I(hpriv) 0
#define spin_lock_irqsave(lock, flags) ((flags) = 0)
#define spin_unlock_irqrestore(lock, flags) ((void)(flags))
struct mv_host_priv {
    unsigned int n_ports;
    void *base, *main_irq_mask_addr;
    u32 main_irq_mask;
};
struct ata_host { struct mv_host_priv *private_data; };
static void writel(u32 data, void *addr) { *(u32 *)addr = data; }
static u32 readl(void *addr) { return *(u32 *)addr; }
"""

CHECKS = r"""
static const struct {
    int count, usecs;
    u32 expected_count, expected_clks;
} cases[] = {
    {0, 0, 0, 0},
    {1, 1, 1, 150},
    {0, 50, 0, 0},
    {4, 50, 4, 7500},
    {4, 0, 0, 0},
    {255, 111848, 255, 16777200},
    {256, 111849, 255, 16777215},
    {-1, 1, 255, 150},
    {1, -1, 1, 16777215},
    {1, 28633116, 1, 104},
};

int main(void)
{
    static u32 regs[0x40000 / 4];
    const unsigned int n = sizeof(cases) / sizeof(*cases);
    for (unsigned int ports = 2; ports <= 4; ports += 2) {
        struct mv_host_priv priv = {
            .n_ports = ports, .base = regs,
            .main_irq_mask_addr = &regs[(ports == 2 ? 0x20024 : 0x1d64) / 4],
        };
        struct ata_host host = { &priv };
        /* Tutte le porte simulano EDMA attivo, con ERR e DONE abilitati. */
        const u32 active = ports == 2 ? 0x0f : 0xff;
        const u32 error_bits = active & 0x55;
        mv_set_main_irq_mask(&host, 0, active);
        for (unsigned int i = 0; i < n; ++i) {
            const u32 coal = cases[i].expected_count ? 0x100 : 0;
            regs[0x2000c / 4] = regs[0x20010 / 4] = UINT32_MAX;
            regs[0x20014 / 4] = 0;
            mv_set_irq_coalescing(&host, cases[i].count, cases[i].usecs);
            assert(regs[0x2000c / 4] == cases[i].expected_count);
            assert(regs[0x20010 / 4] == cases[i].expected_clks);
            assert(regs[0x20014 / 4] == ~0x10U);
            assert(priv.main_irq_mask == (active | coal));
            assert(readl(priv.main_irq_mask_addr) ==
                   (coal ? (error_bits | coal) : active));
            assert(!regs[0x180cc / 4] && !regs[0x180d0 / 4]);
        }
        printf("%u porte: %u casi OK\n", ports, n);
    }
    return 0;
}
"""


def check(path, checks=CHECKS):
    data = path.read_bytes()
    version = VERSIONS.get(hashlib.sha256(data).hexdigest())
    if not version:
        raise ValueError(f"{path}: SHA-256 di sata_mv.c non riconosciuto")
    source = data.decode()

    def section(start, end):
        pos = source.index(start)
        return source[pos:source.index(end, pos)]

    code = "\n".join((
        STUBS,
        "enum {",
        section("MV_PRIMARY_BAR\t", "MV_COMMON_FLAGS"),
        section("PCI_HC_MAIN_IRQ_CAUSE\t", "SOC_LED_CTRL\t"),
        "};",
        section("static inline void writelfl(", "static inline void __iomem *mv_port_base("),
        section("static void mv_write_main_irq_mask(", "static void mv_enable_port_irqs("),
        section("static void mv_set_irq_coalescing(", "/*\n *      mv_start_edma"),
        checks,
    ))
    print(f"Linux {version} ({path})", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "thresholds"
        subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                        "-x", "c", "-", "-o", str(exe)], input=code, text=True, check=True)
        subprocess.run([str(exe)], check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", type=Path, nargs="+", metavar="sata_mv.c")
    for filename in parser.parse_args().sources:
        check(filename)
