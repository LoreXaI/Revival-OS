"""Negative controls on public evidence without accessing private images."""
import copy
from pathlib import Path
import sys
import reduce


def main():
    source=reduce.verify(reduce.read(Path(sys.argv[1])))
    changes=[
        ('cut_signal',15),
        ('counters.adopted',0),
        ('write_commit_calls_transmissions_timeouts.COMMIT',[0,0,0]),
        ('member_views.0.before.needs_recovery',False),
        ('member_views.1.before.journal_start',0),
        ('member_views.1.kernel.prefix_sha256','0'*64),
        ('member_views.1.kernel.image_sha256','0'*64),
        ('member_views.1.kernel.payload_match',False),
        ('member_views.0.journal_only.fsck_discrepancies',[]),
        ('guest_recovered_bytes',[0,0]),
    ]
    for path,value in changes:
        record=copy.deepcopy(source)
        item=record['runs'][0]
        *keys,last=path.split('.')
        for key in keys:
            item=item[key]
        item[last]=value
        try:
            reduce.verify(record)
        except ValueError:
            continue
        raise AssertionError(path)
    print('PASS',len(changes),'mutations rejected')


if __name__=='__main__':
    main()
