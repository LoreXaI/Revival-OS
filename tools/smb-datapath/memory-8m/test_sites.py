"""Small synthetic observer records, no target involved."""
import unittest
from sites import parse_site, summarize


def line(serial=1, replace=None):
    data = [serial*10, serial*10+4, 3, 122960, 3, 0, serial, 0, 14,
            1, 128, 128, 0, 0, 0, 0, 0, 1, 1, 1, 31, 31, 31, 0, 30, 0] + [0]*14
    data[26+5] = 30
    for i, n in (replace or {}).items():
        data[i] = n
    return (",".join(map(str, data))+"\n").encode()


class TestSites(unittest.TestCase):
    def test_complete(self):
        rows = parse_site(line()+line(2, {12:1,13:1,14:1,15:1,22:-1}), 2)
        totals = summarize(rows)
        self.assertEqual(totals["faults_by_site"]["data"], 60)
        self.assertEqual(totals["logical_peak_bytes"], 123008)
        self.assertEqual(totals["message_copy_bytes"], 491840)
        self.assertEqual(totals["recurrence"]["initial_repeats"], 1)
        self.assertEqual(rows[1]["missing_reason"], {"source":"mincore_unavailable"})
        self.assertEqual(rows[0]["offsets"]["data_in_initial"], 208)

    def test_continuous(self):
        import sites_continuous
        raw = b"".join(line(i) for i in range(1, 137)) + line(137, {
            3: 65616, 20: 17, 21: 17, 22: 17})
        wire = dict(message_bytes_histogram={"122960":136,"65616":1}, verified_bytes=16*1024**2)
        result = sites_continuous.reduce_site(lambda *a: None, raw, wire, {}, "software")
        self.assertEqual(result["records"], 137)
        self.assertEqual(result["minor"], 137*30)
        self.assertEqual(result["realloc_calls"], 411)
        self.assertEqual(result["free_calls"], 274)
        self.assertIsNone(sites_continuous.reduce_site(lambda *a: None, None, {}, {}, "software"))
        with self.assertRaises(ValueError):
            sites_continuous.reduce_site(lambda *a: None, raw.replace(b"65616", b"122960"), wire, {}, "software")
        unordered = b"".join(line(i, {3:65616,20:17,21:17,22:17} if i == 135 else {})
                             for i in range(1,138))
        self.assertEqual(sites_continuous.reduce_site(lambda *a: None, unordered, wire, {}, "software"), result)
        with self.assertRaises(ValueError):
            sites_continuous.reduce_site(lambda *a: None, raw, wire | dict(message_bytes_histogram={"122960":137}),
                                         {}, "software")

    def test_public_reduction(self):
        import json
        import site_summary
        rows = parse_site(line()+line(2, {12:1,13:1,14:1,15:1,22:-1}), 2)
        for row in rows:
            del row["offsets"]
        public = json.loads(json.dumps(dict(run_id="r1", status="success", provider_requested="software",
                                            site_records=rows, site_summary=summarize(rows))))
        out = site_summary.report([public])["cases"][0]["sites"]
        self.assertEqual(out["full_page_stats"]["observed"], 1)
        self.assertEqual(out["full_page_stats"]["positive_equal"], 1)
        self.assertEqual(out["full_page_stats"]["missing"], 1)
        public["site_summary"]["thread_minflt"] += 1
        with self.assertRaises(ValueError):
            site_summary.report([public])

    def test_partial(self):
        for key, value in ((3, 50), (5, -12), (6, 2), (7, 1), (8, 13), (9, 4096), (11, 0),
                           (12, 1), (14, 2), (18, 32), (23, -1), (24, 29), (30, -1)):
            with self.assertRaises(ValueError):
                parse_site(line(replace={key:value}), 1)
        with self.assertRaises(ValueError):
            parse_site(line()*257, 257)
        with self.assertRaises(ValueError):
            parse_site(line()+line(2, {9:2, 12:1}), 2)


if __name__ == "__main__":
    unittest.main()
