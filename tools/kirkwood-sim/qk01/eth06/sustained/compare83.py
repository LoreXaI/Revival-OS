# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the one F4-R geometry comparison. A replay never creates a new sample."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from . import require, MIB
from .review83 import flow

FROZEN = '0c9cead0676d7bc4f5e3173ab3e9be191d7866bee5faae9b980661c2b3321ed5'
OBSERVED = '07fda53c1fcec17d5ab36293db28cacf34a51749618511d1b2659f8079b302d4'


def compare(trial, frozen):
    require(sha256(frozen).hexdigest() == FROZEN == trial['forecast_sha256'], 'freeze')
    require(trial['id'] == 'ETH06-F4-R' and trial['eligible'] and trial['reservation_consumed']
            and not trial['fit_allowed'] and trial['execution'] == '83g' and
            trial['archives']['dual-83g']['sha256'] == OBSERVED, 'session')
    require(trial['origin'] == 'physical' and not trial['previous_boot_independent'] and
            trial['md_no_io'] and all(trial['returned'][k] for k in
            ('tcp_cleanup', 'ge0_equivalent', 'ge1_address_absent', 'proxy_dir_removed')), 'return')
    forecasts = json.loads(frozen)['expected_original_segments_by_flow_MiB']['16']
    pair = trial['series']
    require([r['sender'] for r in pair] == ['ge0', 'ge1'], 'ports')
    spans = [r['span_ns'] for r in pair]
    overlap = min(y for _,y in spans) - max(x for x,_ in spans)
    require(overlap == trial['overlap_ns'] and overlap > 0 and
            all(100*overlap >= 95*(y-x) > 0 for x,y in spans), 'overlap')
    answers = {}
    counts = []
    for r in pair:
        require(r['size_B'] == 16*MIB and r['offer_MiB_s'] == 2 and
                r['tx']['mss'] == [1448,1448], 'protocol')
        require(not any(r['nic'][i] for i in [2,3,6,7]) and r['nic'][4] >= r['size_B'], 'NIC')
        count = flow(r)
        counts.append(count)
        answers[r['sender']] = {
            k:dict(predicted=v, observed=count, signed=v-count, absolute=abs(v-count),
                   absolute_pct=100*abs(v-count)/count) for k,v in forecasts.items()}
    return dict(segments=answers, overlap_ns=overlap,
                min_overlap_pct=min(100*overlap/(y-x) for x,y in spans),
                sessions=1, same_boot_as_pilot=True, fit_allowed=False,
                rank_between_ports='tie' if counts[0] == counts[1] else
                ('ge0_more' if counts[0] > counts[1] else 'ge1_more'))


if __name__ == '__main__':
    root = Path(sys.argv[1])
    print(json.dumps(compare(json.loads((root/'dual-h3.json').read_bytes()),
                             (root/'forecast.json').read_bytes()), indent=2, sort_keys=True))
