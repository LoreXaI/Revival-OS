#!/usr/bin/env python3
"""Exercise the real r4/A/B IRQ and NAPI paths with a synthetic MAC and parent."""
import argparse
import csv
import hashlib
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

from check import HERE, section


FIELDS = (
    "profile", "scenario", "main_lag", "ext_lag", "mac_release", "orion_release",
    "readback", "independent_ext", "masked_summary", "hide_raw_ext", "entries",
    "irq_none", "irq_handled", "unhandled", "shared", "polls", "useful_polls",
    "rx", "tx", "link", "expected", "served", "stale_mac", "stale_orion",
    "mac_with_both_masks_off", "late_injections", "main_pending", "ext_pending",
    "orion_pending", "ticks",
    "orion_exceptions", "eth_selected", "eth_masked_in_snapshot", "other_selected",
    "core_rearms", "rearms_pending", "rearms_pending_after_none", "eth_enabled_end",
    "descriptor_pending_end", "unhandled_no_raw", "unhandled_foreign_raw",
    "unhandled_owned_seen", "unhandled_owned_not_seen", "shared_none_no_raw",
    "shared_none_foreign_raw", "shared_none_owned_seen", "shared_none_owned_not_seen",
    "handled_no_owned_read", "acked_in_irq", "completion_refused", "mac_main_rearms_after_refusal",
)
SWEEP_AXES = FIELDS[1:10]
CAUSE_COLUMNS = ("no_raw", "foreign_raw", "owned_seen", "owned_not_seen")


def extract(source, stock):
    return {
        "defs.h": section(source, "#define TXQ_COMMAND", "#define TX_FIFO_URGENT_THRESHOLD")
        + section(source, "struct mv643xx_eth_private {", "\n};") + "\n};\n",
        "driver.h": section(source, "/* netdev ops and related", "static void handle_link_event(")
        + section(
            source,
            "static int mv643xx_eth_poll(" if stock else "#define MV643XX_POLL_QUANTUM",
            "static inline void oom_timer_wrapper(",
        ),
    }


def extract_core(tree):
    makefile = (tree/"Makefile").read_text().splitlines()
    if not {"VERSION = 6", "PATCHLEVEL = 12", "SUBLEVEL = 119"} <= set(makefile):
        raise ValueError("Orion fixture requires Linux 6.12.119")
    orion = (tree/"drivers/irqchip/irq-orion.c").read_text()
    chip = (tree/"kernel/irq/chip.c").read_text()
    generic = (tree/"kernel/irq/generic-chip.c").read_text()
    event = (tree/"kernel/irq/handle.c").read_text()
    init = section(orion, "static int __init orion_irq_init(", "IRQCHIP_DECLARE(orion_intc")
    if not all(token in init for token in (
        "handle_level_irq", "regs.mask = ORION_IRQ_MASK",
        "chip.irq_mask = irq_gc_mask_clr_bit", "chip.irq_unmask = irq_gc_mask_set_bit",
    )) or "chip.irq_ack" in init or "chip.irq_mask_ack" in init:
        raise ValueError("unexpected main Orion IRQ-chip registration")
    return (
        section(generic, "void irq_gc_mask_set_bit(", "EXPORT_SYMBOL_GPL(irq_gc_mask_set_bit)")
        + section(generic, "void irq_gc_mask_clr_bit(", "EXPORT_SYMBOL_GPL(irq_gc_mask_clr_bit)")
        + section(chip, "static inline void mask_ack_irq(", "void unmask_threaded_irq(")
        + section(chip, "static bool irq_check_poll(", "\n/**\n *\thandle_simple_irq")
        + section(event, "irqreturn_t handle_irq_event(struct irq_desc *desc)", "#ifdef CONFIG_GENERIC_IRQ_MULTI_HANDLER")
        + section(chip, "static void cond_unmask_irq(", "EXPORT_SYMBOL_GPL(handle_level_irq)")
        + section(orion, "#define ORION_IRQS_PER_CHIP", "static int __init orion_irq_init("),
        [orion, chip, generic, event],
    )


def verify(rows, stage):
    def selected(profile, scenario):
        return next(r for r in rows if r["profile"] == profile and r["scenario"] == scenario)

    def number(row, field):
        return int(row[field])

    def require(condition, message):
        if not condition:
            raise RuntimeError(f"{stage}: {message}")

    for row in rows:
        require(number(row, "entries") == number(row, "irq_none") + number(row, "irq_handled"),
                "dispatch accounting")
        unhandled = sum(number(row, "unhandled_"+k) for k in CAUSE_COLUMNS)
        peer = sum(number(row, "shared_none_"+k) for k in CAUSE_COLUMNS)
        require(unhandled == number(row, "unhandled") and unhandled + peer == number(row, "irq_none"),
                "IRQ_NONE classification accounting")
        require(number(row, "rearms_pending_after_none") <= number(row, "rearms_pending")
                <= number(row, "core_rearms") <= number(row, "entries") <= number(row, "eth_selected"),
                "core dispatch and rearm accounting")
    for row in (r for r in rows if r["profile"] == "ideal"):
        require(row["expected"] == row["served"], f"ideal delivery {row}")
        if row["scenario"] != "shared-idle":
            continue
        require([number(row, f) for f in ("entries", "irq_none", "unhandled", "shared", "polls")]
                == [1, 1, 0, 1, 0], "shared-only action was misattributed")

    hidden = selected("hidden-raw-control", "tx")
    if stage == "05B":
        require(not number(hidden, "tx") and number(hidden, "ext_pending") == 1
                and number(hidden, "irq_handled") > 0, "hidden EXT did not block TX")
    else:
        require(number(hidden, "tx") == 1, "early EXT acknowledgement failed")

    mac = selected("mac-delay-control", "rx")
    orion = selected("orion-delay-control", "rx")
    require(number(mac, "rx") == 1 and number(mac, "stale_mac") > 0 and not number(mac, "stale_orion"),
            "MAC deassertion latency was not isolated")
    require(number(orion, "rx") == 1 and number(orion, "stale_orion") > 0 and not number(orion, "stale_mac"),
            "Orion pending retention was not isolated")
    raw_class = "unhandled_owned_seen" if stage == "05B" else "unhandled_no_raw"
    require(number(orion, "rearms_pending_after_none") > 0 and number(orion, raw_class) > 0,
            "core did not rearm on a still-pending level after IRQ_NONE")

    split = selected("split-bank-control", "tx")
    require(number(split, "tx") == 1 and bool(number(split, "irq_none")) == (stage == "05B"),
            "split-bank observation failed to distinguish early and deferred EXT ACK")
    require(bool(number(split, "unhandled_owned_seen")) == (stage == "05B"),
            "split-bank IRQ_NONE lost the owned cause correlation")

    for case in ("orion-mask-excludes-cause", "new-cause-after-snapshot"):
        row = selected("core-control", case)
        require([number(row, k) for k in ("orion_exceptions", "eth_selected", "other_selected", "rx")]
                == [2, 1, 1, 1], "a newly eligible source did not wait for the next snapshot")
        require(number(row, "eth_masked_in_snapshot") == (case == "orion-mask-excludes-cause"),
                "cause & mask_cache gate")
    for case in ("disabled-at-entry", "no-action-at-entry"):
        row = selected("core-control", case)
        require([number(row, k) for k in ("eth_selected", "entries", "core_rearms", "eth_enabled_end",
                                         "orion_pending", "descriptor_pending_end")] == [1, 0, 0, 0, 1, 1],
                "blocked descriptor invoked or rearmed its action")
    for case in ("disabled-after-action", "oneshot-active-after-action"):
        row = selected("core-control", case)
        require([number(row, k) for k in ("entries", "core_rearms", "eth_enabled_end", "rx")] == [1, 0, 0, 1],
                "descriptor rearmed after its action left IRQ disabled or oneshot active")

    foreign = selected("claim-control", "foreign-ext-summary")
    require(not number(foreign, "useful_polls") and not number(foreign, "acked_in_irq")
            and bool(number(foreign, "handled_no_owned_read")) == (stage == "R4")
            and bool(number(foreign, "unhandled_foreign_raw")) == (stage != "R4"),
            "foreign summary did not distinguish claim from work")
    masked = selected("claim-control", "shared-rx-while-main-masked")
    require([number(masked, f) for f in ("shared", "rx", "tx", "unhandled")] == [1, 1, 1, 0]
            and number(masked, "shared_none_owned_seen") == (stage != "R4"),
            "shared ingress during masked RX did not distinguish the handlers")
    row = selected("napi-control", "missed-completion-refused")
    require([number(row, k) for k in ("rx", "polls", "completion_refused", "mac_main_rearms_after_refusal")]
            == [1, 2, 1, int(stage == "R4")], "MAC rearm after refused NAPI completion")


def report(datasets):
    def keyed(rows):
        return {tuple(row[k] for k in SWEEP_AXES): row for row in rows if row["profile"] == "sweep"}

    builds = {stage: keyed(rows) for stage, rows in datasets.items()}
    matched = set.intersection(*(set(rows) for rows in builds.values()))
    print(f"Matched sweep conditions: {len(matched)}", file=sys.stderr)
    cases = "stages: scenarios with >0 / total / median / maximum"
    print(cases, file=sys.stderr)
    for stage, build in builds.items():
        rows = [build[key] for key in matched]
        metrics = []
        for field in ("irq_none", "unhandled", "rearms_pending_after_none"):
            counts = [int(row[field]) for row in rows]
            metrics.append(f"{field}={sum(v>0 for v in counts)}/{sum(counts)}/{median(counts):g}/{max(counts)}")
        for prefix in ("unhandled_", "shared_none_"):
            totals = [sum(int(row[prefix+k]) for row in rows) for k in CAUSE_COLUMNS]
            metrics.append(f"{prefix}="+"/".join(map(str, totals)))
        print(stage, *metrics, file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--r4", type=Path, required=True, help="stock r4 mv643xx_eth.c")
    parser.add_argument("--a", type=Path, required=True, help="ETH-05A mv643xx_eth.c")
    parser.add_argument("--b", type=Path, required=True, help="ETH-05B mv643xx_eth.c")
    parser.add_argument("--core-tree", type=Path, required=True,
                        help="prepared Linux 6.12.119 tree for Orion and generic IRQ extracts")
    args = parser.parse_args()
    writer = csv.DictWriter(sys.stdout, fieldnames=("stage", *FIELDS), lineterminator="\n")
    writer.writeheader()
    datasets = {}
    with tempfile.TemporaryDirectory() as work:
        tmp = Path(work)
        header, sources = extract_core(args.core_tree)
        (tmp/"core.h").write_text(header)
        print("IRQ core source SHA-256:", *(hashlib.sha256(s.encode()).hexdigest()
                                            for s in sources), file=sys.stderr)
        for stage, source in (("R4", args.r4), ("05A", args.a), ("05B", args.b)):
            data = source.read_bytes()
            print(f"{stage} {hashlib.sha256(data).hexdigest()}", file=sys.stderr)
            for name, body in extract(data.decode(), stage == "R4").items():
                (tmp/name).write_text(body)
            binary = tmp/"propagation"
            subprocess.run(
                ["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter",
                 "-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                 "-no-pie", "-I", tmp, "-DSTAGE_"+stage, HERE/"propagation.c", "-o", binary],
                check=True,
            )
            result = subprocess.run([binary], check=True, capture_output=True, timeout=15, text=True)
            rows = list(csv.DictReader(result.stdout.splitlines(), fieldnames=FIELDS))
            if result.stderr or not rows or any(None in row or None in row.values() for row in rows):
                raise ValueError(f"{stage}: unexpected fixture output: {result.stderr}")
            verify(rows, stage)
            datasets[stage] = rows
            writer.writerows({"stage": stage, **row} for row in rows)
            print(f"{stage}: {len(rows)} scenarios, negative controls passed", file=sys.stderr)
    report(datasets)


if __name__ == "__main__":
    main()
