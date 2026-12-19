#!/usr/bin/env python3
"""Check physical K5 imports with an extracted simulator on PYTHONPATH."""

import argparse
from pathlib import Path

from adapters.import_k5 import project
from adapters.k5_exchange import load
from dataset import Campaign, audit

from k5_export import check, validate


def verify(path):
    validate(path)
    manifest, tables = load(path)
    check(manifest['source_kind'] == 'physical', 'physical data required')
    campaign = Campaign()
    samples = 0
    for w in tables['windows']:
        run_id = project(campaign, manifest, w, {'batch_id': manifest['batch_id']})
        run = campaign.data['runs'][-1]
        row = campaign.data['windows'][-1]
        check(run_id == row['run_id'] == run['run_id'], 'run reference')
        for field in ('status', 'stop_reason', 'coverage_ns'):
            check(run[field] == w[field], 'run outcome changed')
        for vector, value in (w['irq'] or {}).items():
            check(row['raw_deltas'].get('irq_' + vector) == value, 'lost IRQ vector')
        check(row['sample_counts'].get('dashboard') == w['dashboard_count'], 'dashboard count')
        check(row['percentile_method'] == w['percentile_method'], 'dashboard method')
        for metric in ('dashboard_p95_ns', 'dashboard_p99_ns'):
            check(row['metrics'].get(metric) == w[metric], 'dashboard percentile lost')
        check('cpu_ms_MiB' not in row['metrics'], 'unexpected cross-clock ratio')
        samples += w['dashboard_count'] or 0
    audit(campaign.data)
    print(manifest['batch_id'], len(tables['windows']), 'windows,', samples, 'dashboard samples')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    verify(parser.parse_args().directory)
