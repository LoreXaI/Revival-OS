"""Reconcile a GE1 cumulative read with eight completed data transfers, offline."""
import json
from pathlib import Path
import sys


def require(ok, label):
    if not ok:
        raise ValueError(label)


def reconcile(first, tail, frames, raw):
    require(len(first['rows']) == 6 and len(tail['rows']) == 2, 'two physical series')
    rows = first['rows'] + tail['rows']
    lines = raw.splitlines()
    require(lines[0] == 'NIC statistics:' and len(lines) == 41, 'complete ethtool -S')
    stats = {k.strip(): int(v) for k, v in (line.split(':') for line in lines[1:])}
    require(len(stats) == 40 and min(stats.values()) >= 0, 'distinct counters')
    fields = ('rx_packets', 'rx_bytes', 'rx_errors', 'rx_dropped')
    prev = dict.fromkeys(fields, 0)
    inside = dict.fromkeys(fields, 0)
    outside = dict.fromkeys(fields, 0)
    parts = []
    end = 0
    require(len(frames) == len(rows), 'frame count')
    for i, (row, frame) in enumerate(zip(rows, frames)):
        require(i == row['index'] == frame['index'], 'order')
        require(row['sha256'][1:3] == frame['pins'], 'corresponding raw frames')
        require(row['stats']['full_match'], 'verified delivery')
        pre, post = frame['before'], frame['after']
        a, b = pre['uptime_cs'], post['uptime_cs']
        require(end <= a[0] <= a[1] <= b[0] <= b[1], 'uptime order')
        end = b[1]
        for k in fields:
            require(prev[k] <= pre[k] <= post[k], 'counter reset or wrap')
            change = post[k] - pre[k]
            require(change == row['edge']['ge1'][k], 'frame delta')
            inside[k] += change
            outside[k] += pre[k] - prev[k]
        prev = post
        if i in (5, 7):
            parts.append(dict(frames=i+1, in_windows=inside.copy(), other_to_end=outside.copy()))
    for k in fields:
        require(stats[k] >= prev[k], 'counter decrease at snapshot')
        outside[k] += stats[k] - prev[k]
        require(stats[k] == inside[k] + outside[k], 'counter coverage')
    rx_frames = stats['good_frames_received'] + stats['bad_frames_received']
    rx_octets = stats['good_octets_received'] + stats['bad_octets_received']
    buckets = [v for k, v in stats.items() if k.startswith('frames_')]
    require(len(buckets) == 6, 'size buckets')
    # No assumption of disjoint error classes or one DSACK per duplicate.
    return dict(cumulative=stats, windows=parts, outside=outside,
                mac_frames_minus_driver=rx_frames-stats['rx_packets'],
                mac_octets_minus_driver=rx_octets-stats['rx_bytes'],
                histogram_minus_rx_and_good_tx=sum(buckets)-rx_frames-stats['good_frames_sent'],
                exposures=[dict(index=r['index'], drained=r['drained'],
                    rx_errors=r['edge']['ge1']['rx_errors'],
                    segment_gap=r['sender']['delta']['data_segs_out']-r['receiver']['delta']['data_segs_in'],
                    retrans=r['sender']['delta']['total_retrans'], dsack=r['sender']['delta']['dsack_dups'])
                    for r in rows])


if __name__ == '__main__':
    base = Path(sys.argv[1])
    def read(name):
        return json.loads((base/name).read_bytes())
    print(json.dumps(reconcile(read('first.json'), read('tail.json'), read('frames.json')['frames'],
                               (base/'ethtool-S-eth1.txt').read_text(encoding='ascii')), indent=2))
