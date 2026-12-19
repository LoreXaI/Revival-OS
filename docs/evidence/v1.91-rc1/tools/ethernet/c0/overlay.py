#!/usr/bin/env python3
"""Generate the lab IRQ diagnostics overlay for the pinned Linux drivers."""
import argparse
import hashlib
from pathlib import Path

CONFIG = "CONFIG_MV643XX_ETH_IRQ_DIAG"
MMIO = "CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO"
HASHES = {
    "r4": "4342e279b6d1f2013d977bc9ff2423d9b1600cd8eba54c89fd0b28040e28737b",
    "c1": "f52d4cb79ddeeee88383b229d45a50422c885685d2afd995d58a2130a643cee4",
    "c2": "7473c97b7e578c6c7984bc3245a78ee8523ba1e3ef6a15e0a601081cf55be08d",
}
FIELDS = (
    "irq_total", "irq_handled", "irq_none", "irq_other", "irq_snapshots",
    "irq_rx", "irq_tx", "irq_link", "irq_ext_only", "irq_no_cause",
    "irq_none_ext_only", "irq_handled_ext_only", "irq_no_eligible",
    "irq_main_masked", "irq_ext_masked", "irq_both_masked",
    "napi_schedule_calls", "napi_polls", "napi_zero_budget",
    "napi_repoll_requests", "napi_complete_calls",
    "poll_without_work", "tx_reclaimed",
    "rx_processed", "rx_refilled", "tx_kick_attempts", "link_serviced",
    "rx_refill_failed",
)


def replace_once(source, old, new):
    count = source.count(old)
    if count != 1:
        raise ValueError(f"anchor count {count}: {old[:120]!r}")
    return source.replace(old, new, 1)


def on(code, off=None, config=CONFIG):
    if off is None:
        return f"#ifdef {config}\n{code}\n#endif\n"
    return f"#ifdef {config}\n{code}\n#else\n{off}\n#endif\n"


META = """struct mv643xx_c0_irq {
	u32 cause_main, cause_ext;
	u32 mask_main, mask_ext;
};

struct mv643xx_c0_poll {
	u32 tx, rx, refill, kick, link, failed;
};

struct mv643xx_c0_stats {
""" + "".join(f"\tu64 {field};\n" for field in FIELDS) + """};
"""

HOOKS = """static const char mv643xx_c0_names[][ETH_GSTRING_LEN] = {
""" + "".join(f'\t"c0_{field}",\n' for field in FIELDS) + """};

static_assert(sizeof(struct mv643xx_c0_stats) == ARRAY_SIZE(mv643xx_c0_names) * sizeof(u64));

#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO
static struct mv643xx_c0_irq mv643xx_c0_irq_sample(struct mv643xx_eth_private *mp)
{
	struct mv643xx_c0_irq observation;

	/* Observation only. Never feed these reads back into the handler. */
	observation.cause_main = rdlp(mp, INT_CAUSE);
	observation.cause_ext = rdlp(mp, INT_CAUSE_EXT);
	observation.mask_main = rdlp(mp, INT_MASK);
	observation.mask_ext = rdlp(mp, INT_MASK_EXT);
	return observation;
}
#endif

static void mv643xx_c0_irq_record(struct mv643xx_eth_private *mp,
				  const struct mv643xx_c0_irq *observation,
				  irqreturn_t ret)
{
	struct mv643xx_c0_stats *stats = &mp->c0_stats;
	unsigned long flags;

	spin_lock_irqsave(&mp->c0_lock, flags);
	stats->irq_total++;
	stats->irq_handled += ret == IRQ_HANDLED;
	stats->irq_none += ret == IRQ_NONE;
	stats->irq_other += ret != IRQ_HANDLED && ret != IRQ_NONE;
	if (observation) {
		const u32 main_known = INT_TX_END | INT_RX;
		const u32 ext_known = INT_EXT_TX | INT_EXT_LINK_PHY;
		u32 ext = observation->cause_ext & observation->mask_ext & ext_known;
		u32 main = observation->cause_main & observation->mask_main & main_known;
		bool ext_only = (observation->cause_main & INT_EXT) &&
				!(observation->cause_main & main_known) &&
				!(observation->cause_ext & ext_known);

		stats->irq_snapshots++;
		stats->irq_rx += !!(main & INT_RX);
		stats->irq_tx += !!((main & INT_TX_END) | (ext & INT_EXT_TX));
		stats->irq_link += !!(ext & INT_EXT_LINK_PHY);
		stats->irq_ext_only += ext_only;
		stats->irq_no_cause += !observation->cause_main && !observation->cause_ext;
		stats->irq_none_ext_only += ext_only && ret == IRQ_NONE;
		stats->irq_handled_ext_only += ext_only && ret == IRQ_HANDLED;
		stats->irq_no_eligible += !main && !ext;
		stats->irq_main_masked += !observation->mask_main;
		stats->irq_ext_masked += !observation->mask_ext;
		stats->irq_both_masked += !observation->mask_main && !observation->mask_ext;
	}
	spin_unlock_irqrestore(&mp->c0_lock, flags);
}

static void mv643xx_c0_schedule(struct mv643xx_eth_private *mp)
{
	unsigned long flags;

	spin_lock_irqsave(&mp->c0_lock, flags);
	mp->c0_stats.napi_schedule_calls++;
	spin_unlock_irqrestore(&mp->c0_lock, flags);
}

static void mv643xx_c0_poll_record(struct mv643xx_eth_private *mp,
				   const struct mv643xx_c0_poll *sample,
				   int budget, int returned)
{
	struct mv643xx_c0_stats *stats = &mp->c0_stats;
	unsigned long flags;

	spin_lock_irqsave(&mp->c0_lock, flags);
	stats->napi_polls++;
	stats->napi_zero_budget += !budget;
	stats->napi_repoll_requests += budget > 0 && returned == budget;
	stats->napi_complete_calls += budget > 0 && returned < budget;
	stats->poll_without_work += !(sample->tx || sample->rx || sample->refill ||
				     sample->kick || sample->link);
	stats->tx_reclaimed += sample->tx;
	stats->rx_processed += sample->rx;
	stats->rx_refilled += sample->refill;
	stats->rx_refill_failed += sample->failed;
	stats->tx_kick_attempts += sample->kick;
	stats->link_serviced += sample->link;
	spin_unlock_irqrestore(&mp->c0_lock, flags);
}

static void mv643xx_c0_get_stats(struct mv643xx_eth_private *mp, u64 *data)
{
	unsigned long flags;

	spin_lock_irqsave(&mp->c0_lock, flags);
	memcpy(data, &mp->c0_stats, sizeof(mp->c0_stats));
	spin_unlock_irqrestore(&mp->c0_lock, flags);
}
"""

IRQ_WRAPPER = """#undef mv643xx_eth_irq
static irqreturn_t mv643xx_eth_irq(int irq, void *dev_id)
{
	struct net_device *dev = dev_id;
	struct mv643xx_eth_private *mp = netdev_priv(dev);
#ifdef CONFIG_MV643XX_ETH_IRQ_DIAG_MMIO
	struct mv643xx_c0_irq sample = mv643xx_c0_irq_sample(mp);
	const struct mv643xx_c0_irq *observation = &sample;
#else
	const struct mv643xx_c0_irq *observation = NULL;
#endif
	irqreturn_t ret = mv643xx_c0_irq_body(irq, dev_id);

	mv643xx_c0_irq_record(mp, observation, ret);
	return ret;
}"""


def instrument_poll(source, variant):
    start = source.index("static int mv643xx_eth_poll(struct napi_struct *napi, int budget)")
    end = source.index("\nstatic inline void oom_timer_wrapper", start)
    body = source[start:end]
    local = "\tstruct mv643xx_c0_poll c0 = {};"
    body = replace_once(body, "\tint work_done;\n", "\tint work_done;\n" + on(local))
    for statement, field in (
        ("\t\t\thandle_link_event(mp);", "link"),
        ("\t\t\ttxq_kick(mp->txq + queue);", "kick"),
    ):
        body = replace_once(body, statement + "\n", statement + "\n" + on(f"\t\t\tc0.{field}++;"))

    # Sample charged work directly when the stock work_done includes it.
    statements = [("rxq_process(mp->rxq + queue, work_tbd)", "rx")]
    if variant == "r4":
        statements.append(("txq_reclaim(mp->txq + queue, work_tbd, 0)", "tx"))
    if variant != "c2":
        statements.append(("rxq_refill(mp->rxq + queue, work_tbd)", "refill"))
    for old, field in statements:
        stmt = f"\t\t\twork_done += {old};"
        enabled = f"\t\t\tint c0_done = {old};\n\n\t\t\twork_done += c0_done;\n\t\t\tc0.{field} += c0_done;"
        body = replace_once(body, stmt + "\n", on(enabled, stmt))

    def record(indent, returned):
        # The prologue clears any previous OOM. The first failed allocation
        # sets it and excludes all later refill attempts in this callback.
        code = ["c0.failed = !!mp->oom;"]
        if variant != "r4":
            code.append("c0.tx = TX_CREDIT - tx_left;")
        if variant == "c2":
            code.append("c0.refill = REFILL_CREDIT - refill_left - c0.failed;")
        code.append(f"mv643xx_c0_poll_record(mp, &c0, budget, {returned});")
        return "\n".join("\t"*indent + line for line in code)

    if variant != "r4":
        old = "\t\t\t\treturn budget;"
        enabled = "\t\t\t{\n" + record(4, "budget") + "\n" + old + "\n\t\t\t}"
        body = replace_once(body, old + "\n", on(enabled, old))
    completion = "\tif (work_done < budget) {\n"
    body = replace_once(body, completion, on(record(1, "work_done")) + completion)
    if body.count("return ") != (1 if variant == "r4" else 3):
        raise ValueError("unaccounted poll exit")
    return source[:start] + body + source[end:]


def instrument_ethtool(source):
    start = source.index("static void mv643xx_eth_get_strings(")
    next_fn = source.index("\nstatic void mv643xx_eth_get_ethtool_stats", start)
    body = source[start:next_fn]
    body = replace_once(body, "\t}\n}\n", on(
        "\t\tmemcpy(data + ARRAY_SIZE(mv643xx_eth_stats) * ETH_GSTRING_LEN,\n"
        "\t\t       mv643xx_c0_names, sizeof(mv643xx_c0_names));"
    ) + "\t}\n}\n")
    source = source[:start] + body + source[next_fn:]
    next_fn = source.index("\nstatic int mv643xx_eth_get_sset_count(")
    end_stats = source.rindex("\n}\n", 0, next_fn)
    source = source[:end_stats+1] + on(
        "\tmv643xx_c0_get_stats(mp, data + ARRAY_SIZE(mv643xx_eth_stats));"
    ) + source[end_stats+1:]
    return replace_once(source, "\t\treturn ARRAY_SIZE(mv643xx_eth_stats);\n", on(
        "\t\treturn ARRAY_SIZE(mv643xx_eth_stats) + ARRAY_SIZE(mv643xx_c0_names);",
        "\t\treturn ARRAY_SIZE(mv643xx_eth_stats);",
    ))


def overlay(source, variant):
    source = replace_once(source, "struct mv643xx_eth_private {\n",
                          on(META.rstrip()) + "\nstruct mv643xx_eth_private {\n" +
                          on("\tspinlock_t c0_lock;\n\tstruct mv643xx_c0_stats c0_stats;"))
    anchor = "/* rxq/txq helper functions *************************************************/"
    source = replace_once(source, anchor, on(HOOKS.rstrip()) + "\n" + anchor)
    source = replace_once(source, "static irqreturn_t mv643xx_eth_irq(int irq, void *dev_id)",
                          on("#define mv643xx_eth_irq mv643xx_c0_irq_body") +
                          "static irqreturn_t mv643xx_eth_irq(int irq, void *dev_id)")
    start = source.index("static irqreturn_t mv643xx_eth_irq(int irq, void *dev_id)")
    end = source.index("\nstatic void handle_link_event(", start)
    source = source[:end] + "\n" + on(IRQ_WRAPPER) + source[end:]
    source = replace_once(source, "\tmv643xx_eth_irq(dev->irq, dev);\n",
                          on("\tmv643xx_c0_irq_body(dev->irq, dev);",
                             "\tmv643xx_eth_irq(dev->irq, dev);"))
    schedule = "\tnapi_schedule(&mp->napi);\n"
    if source.count(schedule) != 2:
        raise ValueError("unexpected NAPI call-site count")
    source = source.replace(schedule, schedule + on("\tmv643xx_c0_schedule(mp);"))
    source = replace_once(source, "\tspin_lock_init(&mp->mib_counters_lock);\n",
                          "\tspin_lock_init(&mp->mib_counters_lock);\n" +
                          on("\tspin_lock_init(&mp->c0_lock);"))
    source = instrument_poll(source, variant)
    return instrument_ethtool(source)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=HASHES)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    current = args.source.read_bytes()
    if hashlib.sha256(current).hexdigest() != HASHES[args.variant]:
        parser.error("input hash differs from the recorded variant")
    with args.output.open("x") as stream:
        stream.write(overlay(current.decode(), args.variant))


if __name__ == "__main__":
    main()
