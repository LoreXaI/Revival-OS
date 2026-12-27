# SPDX-License-Identifier: GPL-3.0-or-later
import unittest

from . import replay95, supplement95 as s


class PublishedCell(unittest.TestCase):
    def setUp(self):
        d = dict(global_ticks=[5, 0, 7, 85, 2, 0, 1, 0], smb_gaps_ns=[510_000_000]+[10]*48,
                 smb_task_ticks=[1, 2], smb_sender=dict(data_segs_out=100, total_retrans=2))
        m = dict(busy_ms=130., softirq_ms=10., smb_ns=10**9, smb_MiB_s=49.,
                 smb_first_ns=510_000_000, smb_gap_ns=10, smb_ge500ms=1)
        x = dict(busy_fraction=0.13, span_ms=1000, smb_task_ms_MiB=30/49, smb_total_retrans=2,
                 smb_retrans_per_kseg=20., smb_retrans_per_MiB=2/49)
        self.row = dict(detail=d, metrics=m, extra=x, spec=s.plan()[4])

    def test_first_separate_from_between(self):
        replay95.audit_cell(self.row)
        self.row['metrics']['smb_gap_ns'] = self.row['metrics']['smb_first_ns']
        with self.assertRaisesRegex(ValueError, 'SMB'):
            replay95.audit_cell(self.row)

    def test_missing_segment_count(self):
        self.row['detail']['smb_sender']['data_segs_out'] = None
        with self.assertRaisesRegex(ValueError, 'TCP'):
            replay95.audit_cell(self.row)
        self.row['extra']['smb_retrans_per_kseg'] = None
        replay95.audit_cell(self.row)

    def test_cpu_excludes_iowait(self):
        self.row['metrics']['busy_ms'] += 20
        with self.assertRaisesRegex(ValueError, 'CPU'):
            replay95.audit_cell(self.row)

    def test_prep_veto_cannot_replace_admission(self):
        item = dict(id='01-rx-000', manifest_sha256='a'*64, status='admitted')
        veto = dict(item, manifest_sha256='b'*64, status='excluded')
        obs = dict(receipt_indexes=[dict(index=[veto]), dict(index=[item])],
                   rows=[dict(admitted=True, manifest_sha256='a'*64)])
        replay95.audit_index(obs)
        obs['receipt_indexes'].reverse()
        with self.assertRaisesRegex(ValueError, 'after admission'):
            replay95.audit_index(obs)
        obs['receipt_indexes'].pop(0)
        with self.assertRaisesRegex(ValueError, 'receipt index'):
            replay95.audit_index(obs)

    def test_unstarted_cannot_become_diagnostic(self):
        log = dict(slots=12, fit_allowed=False, prior_identity=dict(manifest_sha256='a'*64, exposure=False),
                   local_r6=dict(exposure=False), exposed=list(range(1, 11)), admitted=[1, 2, 3, 4, 7, 8],
                   diagnostic_09={})
        obs = dict(receipt_indexes=[], rows=[{}]*12, pre_load_manifest_sha256='a'*64)
        with self.assertRaisesRegex(ValueError, 'closed 95 population'):
            replay95.audit_operations(obs, log)
