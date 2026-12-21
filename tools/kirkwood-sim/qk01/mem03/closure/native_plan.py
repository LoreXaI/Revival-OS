"""Protocol only. No deployment, device operations or firmware modifications."""
import json


def plan():
    arms = {"A": "xor_blocks", "B": "dma0_qd1"}
    rows = []
    for pair, order in enumerate(("AB", "BA", "BA", "AB"), 1):
        for pos, letter in enumerate(order, 1):
            rows.append(dict(id=f"native-p-{pair:02d}-{pos}", pair=pair, position=pos, arm=arms[letter]))
    return dict(schema="mem03-native-plan-v1", status="proposed", authorized=False,
                fit_allowed=False, candidate_change=False, qd2=False,
                primary=dict(profile="X0D", operations=2048, size_B=4096, slots=8,
                             qd=1, reader_unit_B=131072, reader_resident_B=8388608,
                             horizon_ms=500, diagnostics_ms=[50, 1000],
                             work="P xor D0 xor D1", scan_B_per_op=4096,
                             native_explicit_sources=2, dma_sources=3, dma_out_of_place=True,
                             include_restore_and_final_scan=True, trials=rows),
                prerequisites=["module_abi", "cpu_template", "guard_and_teardown",
                               "identical_input", "cpu_and_dma_clean_and_bad_parity_controls"],
                gates=dict(min_median_paired_reader_pct=5, all_reader_deltas_positive=True,
                           max_slowdown_pct=10, p95_margin_ns_floor=1000000, p95_margin_pct=10,
                           finish_within_horizon=True, mismatches=0, incomplete="inconclusive"),
                md_confirmation=dict(required=True, conditional=True, profile_pair=["X0D", "X1D"],
                                     change="CONFIG_ASYNC_TX_DMA", bypass_0011=False, raid="raid5",
                                     loop_members=3, backing="tmpfs", logical_checks=1024, historical_read_sectors_per_member=7808,
                                     paired_blocks=4, concurrent_reader=True, horizon_ms=500,
                                     stages=["full_stripe", "partial_stripe", "check_p"],
                                     timing="separate P check from write controls",
                                     extend_only_after="kernel timestamp or qualified resolution",
                                     additional_required=["boot_order_control", "raid6", "raid1", "other_async_tx_paths"]))


if __name__ == "__main__":
    print(json.dumps(plan(), indent=2))
