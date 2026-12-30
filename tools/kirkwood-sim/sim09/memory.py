"""SIM-09. Costs are synthetic CPU sensitivity, never simulated wall times."""
from diagv3.rx import ledger

GUEST = 'f277578916f8d14a10e753af4225c963b1e5c620'
# diag-v3-rx/v2 checks.tmpfs.pair/mixed, ext4.cases.g3, checks.ext4.load2/3.
# The mixtures differ: resident seed, overlapping writers, held-memory variant.
CASES = {
    'tmpfs_first': (4096, 4096, 37), 'tmpfs_seed': (4096, 4032, 37),
    'tmpfs_rewrite': (4096, 0, 37), 'ext4_first': (4096, 3966, 37),
    'ext4_rewrite': (4096, 0, 37), 'ext4_overlap': (18432, 9844, 0),
    'ext4_held': (24576, 13168, 0), 'tmpfs_pressure': (73728, 49152, 0),
}
REFILL = (0, 1500, 3000)


def scenario(name, copies):
    """Increment vs mode 20. Net refill after displaced ordinary allocation."""
    full, donated, tail = CASES[name]
    g = ledger(full*4096 + tail, donated, 128)
    # Hypothetical costs, one ext4 spare per full eligible RPC even on rewrite.
    fixed = 100*g['offers'] + 500*donated + 500*(full//64 if name.startswith('ext4') else 0)
    gross = [ns/4096*donated - fixed for ns in copies]
    return dict(offers=full, refill_slots=g['refill_slots'], residual_B=g['residual_B'],
                refill_break_even_ns=[round(x/donated, 2) for x in gross] if donated else None,
                margin_ns=[[round(x-r*donated) for x in gross] for r in REFILL])


def evaluate(data):
    p, c = data['profile'], data['rx_controls']
    if p['nfs_max_kib'] != 256 or p['fit_allowed'] is not False or p['hz'] != 100:
        raise ValueError('H3 N256 only')
    rows = c['copies']
    orders = [{r['mode']: r['cpu_ns'] for r in block} for block in (rows[:18], rows[18:])]
    if any(len(o) != 18 or min(o.values()) <= 0 for o in orders) or list(orders[0]) != list(reversed(orders[1])):
        raise ValueError('copy orders')
    align = {}
    for h, rpc, second in [('128', 'rpc', 'xdrpages'), ('112', 'rpc112', 'pages112')]:
        first = [o['xdr'+h]-o[rpc] for o in orders]
        last = [o[second]-o['pages'] for o in orders]
        align[h] = dict(socket=first, cache=last, conditional_sum=[a+b for a,b in zip(first,last)])
    pages = [o['pages'] for o in orders]
    cases = {k: scenario(k, pages) for k in CASES}
    pressure = {}
    for name, modes in [('ab', [0,23]), ('ba', [23,0])]:
        pair = c['guest_pressure'][name]
        if [r['mode'] for r in pair] != modes or any(
                (r['rounds'],r['held_B'],r['oom_kill']) != (48,169<<20,0) for r in pair):
            raise ValueError('unmatched pressure')
        a,b = sorted(pair, key=lambda x:x['mode'])
        extra = b['allocstall_normal']-a['allocstall_normal']
        # Cross both independent H3 copy orders with each guest ordering.
        # Hypothetical CPU charge only. 23 vs 0 includes ALIGN, unlike 23 vs 20.
        budget = cases['tmpfs_pressure']['margin_ns'][1]
        pressure[name] = dict(extra_allocstall=extra, extra_scan=b['pgscan_direct']-a['pgscan_direct'],
            conditional_ns_per_extra_at_1500={
                h:[round((x+18*y)/extra) if extra>0 and x+18*y>0 else None
                   for x,y in zip(budget, d['conditional_sum'])] for h,d in align.items()})
    return dict(guest=GUEST, align_saved_ns_16MiB=align, aligned_copy_ns_16MiB=pages,
                page_vs_20=cases, refill_ns=list(REFILL), assumed_ns=dict(offer=100, adopt=500, ext4_spare=500),
                pressure_23_vs_0=pressure, excluded='stress unequal held_B, ext4 held lacks paired control',
                reopen='Both orders above max(20 ms, AA), 0/20/23 matched pressure and verified adoption. '
                       '25 isolated integrity first. No conversion of guest counts to time.')
