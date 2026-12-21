# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate conditional TX accounting from timing and from measured CPU.

No IRQ, CPU or DMA timing is inferred from packet counts. The price vector
describes *incremental*, disjoint costs for sensitivity only. An unknown
price with a nonzero count makes that component and the total unknown.
"""
from math import isfinite
from .analysis import checked, require, MIB

# Units of work are different. In particular the cost of a DMA map may
# depend on its direction, length, alignment and cache state.
EVENTS = ("driver_segments", "stack_segments", "map_single", "map_page",
          "unmap_single", "unmap_page", "linear_ok", "descriptors", "reclaimed")


def native_counts(bank):
    """H3 T0 v2 TX counter deltas. Only derive identities for error-free batches."""
    keys = ("xmit", "busy", "drop", "linear", "tso", "segments", "descriptors",
            "small", "map_head", "map_frag", "map_tso")
    require(all(checked(bank.get(k)) is not None for k in keys), "incomplete T0")
    require(bank.get("continuous") is True, "port discontinuity")
    require(bank["busy"] <= bank["linear"] <= bank["xmit"], "linearization")
    failed = sum(bank[k] for k in ("map_head", "map_frag", "map_tso"))
    clean = not failed and not bank["drop"]
    skb = bank["xmit"] - bank["busy"] - bank["drop"]
    seg = bank["segments"]
    require(bank["tso"] <= skb and seg >= bank["tso"] and
            bool(seg) == bool(bank["tso"]), "TSO population")
    frames = skb - bank["tso"] + seg
    maps = bank["descriptors"] - seg - bank["small"]
    if clean:
        require(maps >= skb - bank["tso"] and
                bank["descriptors"] >= frames + seg, "descriptor balance")
    # TSO headers and tiny copies point into coherent memory. Reclaim in
    # another interval cannot be backfilled from a count of submissions.
    return dict(descriptors=bank["descriptors"], tx_skb=skb, tso_skb=bank["tso"],
                tso_segments=seg, submitted_frames=frames if clean else None,
                inferred_maps=maps if clean else None, map_fail=failed,
                linear_attempt=bank["linear"], linear_ok=bank["linear"]-bank["busy"])


def sensitivity(events, prices_ns, payload_B):
    require(checked(payload_B) and set(events) <= set(EVENTS)
            and set(prices_ns) <= set(EVENTS), "invalid cost input")
    costs = {}
    for key in EVENTS:
        n = checked(events.get(key))
        unit = prices_ns.get(key)
        require(unit is None or (type(unit) in (float, int) and isfinite(unit) and unit >= 0),
                "invalid price")
        costs[key] = (0 if n == 0 else None if n is None or unit is None
                      else n * unit * MIB / payload_B)
    total = None if None in costs.values() else sum(costs.values())
    return dict(incremental_ns_per_MiB=costs, total_ns_per_MiB=total,
                fit_allowed=False, source_kind="sensitivity")


def distinguish(a, b):
    """Check if one aggregate price can be isolated in a matched pair.

    Returns the differing counts only. No causal inference or price estimate.
    """
    unknown, changed = [], {}
    for key in EVENTS:
        x, y = checked(a.get(key)), checked(b.get(key))
        if x is None or y is None:
            unknown.append(key)
        elif x != y:
            changed[key] = y - x
    return dict(unknown=unknown, delta=changed,
                single_count_contrast=not unknown and len(changed) == 1)


def layout(route, frames, extra_fragments=0):
    """What-if for complete, drained, error-free TX. No time extrapolation.

    'stack' assumes the generic software GSO path was independently identified.
    A non-GSO skb at the driver alone cannot establish that fact. For a TSO
    skb, a payload fragment crossing a page may require additional single maps.
    No tiny bounce copies, no retransmissions or background frames here.
    """
    require(route in ("driver", "stack") and checked(frames) and
            checked(extra_fragments) is not None, "geometry")
    driver = route == "driver"
    single = frames + (extra_fragments if driver else 0)
    page = 0 if driver else extra_fragments
    desc = single + page + (frames if driver else 0)
    return dict(driver_segments=frames if driver else 0,
                stack_segments=0 if driver else frames,
                map_single=single, map_page=page, unmap_single=single,
                unmap_page=page, linear_ok=0, descriptors=desc, reclaimed=desc)


def frame_balance(mac, header_B=66, fcs_B=4):
    """Diagnostic port-level balance. All deltas from one ethtool bracket.

    H3 updates driver totals, then MIB counters. They are not atomic.
    Model an untagged IPv4 stream with timestamps by default. Padding, mixed
    headers, autonomous frames and edge carry can leave signed residuals.
    No attribution to a socket, inference of lost packets or price fitting.
    """
    require(checked(header_B) and checked(fcs_B) is not None, "geometry")
    keys = ("good_frames_sent", "tx_packets", "good_octets_sent", "tx_bytes")
    frames, skbs, wire, submitted = [checked(mac.get(k)) for k in keys]
    extra = None if frames is None or skbs is None else frames - skbs
    excess = None if None in (wire, submitted, frames) else wire - submitted - frames*fcs_B
    residual = None if None in (excess, extra) else excess - header_B*extra
    return dict(extra_frames=extra, excess_excluding_fcs_B=excess,
                assumed_header_B=header_B, assumed_fcs_B=fcs_B,
                residual_B=residual, scope="port", fit_allowed=False)


def t0_window(bank):
    """One bounded T0 v3 interval, counters differenced and peak freshly reset.

    Fill is sampled after each successful submission, drain after each
    reclaim lock including empty passes. Neither is time-weighted.
    """
    base = native_counts(bank)
    keys = ('map_tso_ok', 'map_head_ok', 'map_frag_ok', 'unmap_single', 'unmap_page',
            'coherent_reclaim', 'linear_ok', 'peak', 'reclaim_locks', 'stops', 'wakes')
    require(all(checked(bank.get(k)) is not None for k in keys), 'incomplete T0 v3')
    edges = [0, 1, 16, 64, 148, 256, 295, 384]
    for name, count in (('fill',base['tx_skb']), ('drain',bank['reclaim_locks'])):
        bins = bank[name]
        require(len(bins)==len(edges) and all(checked(x) is not None for x in bins)
                and sum(bins)==count, 'ring sample count')
    require(bank.get('fresh_peak') is True and bank['peak'] <= 512, 'ring peak')
    require(bank['fill'][0] == 0 and
            max((i for i,v in enumerate(bank['fill']) if v),default=0)
            == max(i for i,v in enumerate(edges) if v <= bank['peak']), 'fill peak')
    single = bank['map_tso_ok'] + bank['map_head_ok']
    page = bank['map_frag_ok']
    require(base['linear_ok'] == bank['linear_ok'], 'linearization balance')
    if base['inferred_maps'] is not None:
        require(base['inferred_maps'] == single+page and
                bank['map_head_ok'] == base['tx_skb']-base['tso_skb'], 'map balance')
    released = bank['unmap_single'] + bank['unmap_page']
    return dict(base, map_ok=single+page, map_single=single, map_page=page,
                unmap=released, unmap_single=bank['unmap_single'], unmap_page=bank['unmap_page'],
                map_minus_unmap=single+page-released,
                reclaimed=released+bank['coherent_reclaim'],
                ring_peak=bank['peak'], stops=bank['stops'], wakes=bank['wakes'],
                ring=dict(lower_edges=edges, fill=bank['fill'], drain=bank['drain'],
                          weighting='events', time_weighted=None))


def decoded_window(capture, *, continuous, fresh_peak):
    """Import an already verified H3 v3 bank. Require explicit edge evidence.

    A sample overflow loses poll timing coverage. Totals can still be
    cross-checked. A cumulative peak cannot be differenced between snapshots.
    """
    require(capture['schema'] == 't0-h3-v3' and capture['fit_allowed'] is False
            and capture['source'] in ('physical', 'ring_source'), 'unexpected bank')
    o = capture['occupancy']
    require(tuple(o['edges']) == (0, 1, 16, 64, 148, 256, 295, 384), 'ring bins')
    bank = dict(capture['totals'], fill=o['post_submit'], drain=o['post_reclaim'],
                continuous=continuous, fresh_peak=fresh_peak)
    for name in ('map_tso', 'map_head', 'map_frag'):
        bank[name] = bank[name+'_fail']
    tx = t0_window(bank)
    require(tx['reclaimed'] == bank['tx_desc'] + bank['forced'], 'release')
    return dict(tx=tx, source=capture['source'], lost_polls=checked(capture['lost']),
                fit_allowed=False, port=capture['bank'])
