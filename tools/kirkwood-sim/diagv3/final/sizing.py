"""Conditional signals in CPU ns, from the frozen SIM-09 extract."""
from hashlib import sha256
from pathlib import Path

from dataset import decode
from diagv3.timing import check
from sim09.resolution import TICK_NS, budget

BASE = Path(__file__).resolve().parents[4] / 'wiki/docs/testing/evidence/sim09/v1'
PIN = 'f906ee0940ad20d3a8e3ee39d78172b2efc286cc722af51e57cc53c79f4f14e0'


def read(name, pin):
    raw = (BASE/name).read_bytes()
    check(sha256(raw).hexdigest() == pin, 'SIM-09 '+name)
    return decode(raw)


def floor(aa_ticks):
    check(type(aa_ticks) is int and aa_ticks >= 0, 'absolute A/A dispersion in ticks')
    return max(2, aa_ticks)*TICK_NS


def guard(dose, aa_ticks, rate, count, ref_mib):
    threshold = floor(aa_ticks)
    row = budget(dose, rate, count, ref_mib, aa_ticks*10/dose)
    return dict(row, threshold_ns=threshold, signal_above_floor=count*dose*500/ref_mib>threshold,
                ordering_proven=False, physical_admission=False)


def page(block, repeats, aa_ticks):
    """CPU at 1,500 ns net refill. Independent fresh files with same eligibility."""
    check(type(repeats) is int and repeats > 0, 'repeat count')
    threshold = floor(aa_ticks)
    vs_align = block['page_vs_20']['tmpfs_first']['margin_ns'][block['refill_ns'].index(1500)]
    align = block['align_saved_ns_16MiB']['128']['conditional_sum']
    # ALIGN deltas are isolated copy probes on 16 MiB. Tail cost unknown.
    vs_ref = [p+a for p,a in zip(vs_align, align)]
    check(min(vs_ref+vs_align)>0, 'non-positive source sensitivity')
    return dict(repeats=repeats, useful_B=(16*2**20+37)*repeats,
                tmpfs_data_if_retained_B=(16*2**20+4096)*repeats,
                threshold_ns=threshold, page_minus_align_saved_ns=[p*repeats for p in vs_align],
                page_minus_ref_saved_ns=[p*repeats for p in vs_ref],
                equivalent_first_writes_needed=threshold//min(vs_ref+vs_align)+1,
                signal_above_floor=min(vs_ref+vs_align)*repeats>threshold)


def cb128(tested, copies, aa_ticks):
    check(type(tested) is int and type(copies) is int and 0 <= copies <= tested, 'CB128')
    return dict(tested=tested, copied=copies, minimum_integer_net_ns_per_copy=(
        floor(aa_ticks)//copies+1 if copies else None))


def forecast(aa_ticks=0, repeats=6):
    manifest = read('manifest.json', PIN)
    attachments = manifest['attachments']
    tx = read('tx.json', attachments['tx.json'])['guard']
    rx = read('rx.json', attachments['rx.json'])
    ra = read('read.json', attachments['read.json'])
    n = tx['steady_count']
    check(n==622 and tx['mask']==963, 'diagnostic scope')
    rate = tx['hypothetical_service_MiB_s']
    markers = ra['markers']['bdi128']
    return dict(sim09_sha256=PIN, dataset=manifest['dataset_id'], fit_allowed=False,
                floor_ticks=max(2,aa_ticks), aa_ticks=aa_ticks, guard_net_ns=500,
                guard=[guard(mib,aa_ticks,rate,n,255/16) for mib in (256,512,1024)],
                cb128_best_case={k:cb128(v['tested'],v['possible'],aa_ticks)
                                 for k,v in rx['cb128']['cases'].items()},
                tmpfs_refill_ns=1500, tmpfs=page(rx['memory'],repeats,aa_ticks),
                local64_ideal={k:{'grants':s['grants'][k1], 'tail_kib':s['tail_kib'][k1]}
                               for k,k1 in [('stop16',0),('stop16plus192',2)]
                               for s in [markers['arms_kib']['512']]},
                guest_36MiB_grant_first_page={'local':[40,4128],'nfs':[22,6528]},
                mmio='Unresolved ordering. No guard trial recommended.',
                units='1 tick = 10 ms. For each sensitivity supply A/A at that exact dose.',
                primary='local and NFS long throughput separately, short total sectors beyond useful bytes',
                veto='Integrity, recovery or concurrent service regression. No deployment decision.')
