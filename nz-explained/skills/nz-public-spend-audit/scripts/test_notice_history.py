"""Synthetic AusTender controls. Run with python3 -B test_notice_history.py."""
import json
from pathlib import Path
import tempfile
import unittest

from notice_history import analyse, read

END = "2025-07-03"
BASE = dict(notice="CN001", parent=None, original_published="2025-06-20", amendment_published=None,
            captured="2025-06-24", source="xlsx", whole_value=100000)
A1 = dict(BASE, notice="CN001-A1", parent="CN001", amendment_published="2025-07-02",
          source="api", captured=END, whole_value=120000)
A2 = dict(A1, notice="CN001-A2", amendment_published=END, whole_value=130000)


def first(*rows):
    return analyse(rows, END, END)["contracts"][0]


class NoticeHistory(unittest.TestCase):
    def test_exchange_cutoffs(self):
        rows = [BASE, dict(BASE, source="api", captured="2025-06-25"), A1, dict(A2, amendment_published=None)]
        for pub, cap, n, value, pending in [
              ("2025-06-30", "2025-06-30", 1, "100000.00", 0),
              ("2025-06-30", END, 1, "100000.00", 1),
              ("2025-07-02", "2025-07-02", 1, "100000.00", 0),
              ("2025-07-02", END, 2, "120000.00", 1),
              (END, END, 2, "120000.00", 1)]:
            for order in (rows, rows[::-1]):
                c = analyse(order, pub, cap)["contracts"][0]
                self.assertEqual((len(c["dated_versions"]), c["dated_value"], len(c["undated"])), (n,value,pending))
                self.assertEqual(len(c["dated_versions"][0]["evidence"]), 2)
                self.assertFalse(c["observed_changes"])

    def test_previous_observed(self):
        c = first(A2, BASE, A1, A1)
        self.assertFalse(c["review"])
        self.assertEqual([x["change"] for x in c["observed_changes"]], ["20000.00", "10000.00"])
        self.assertEqual(c["observed_changes"][1]["previous"], "CN001-A1")
        self.assertEqual(len(c["dated_versions"][1]["evidence"]), 2)
        c = first(BASE, dict(A1, whole_value="99999.99"), dict(A2, whole_value="99999.99"))
        self.assertEqual([x["change"] for x in c["observed_changes"]], ["-0.01", "0.00"])
        self.assertEqual([x["direction"] for x in c["observed_changes"]], ["decrease", "unchanged"])

    def test_conflict_is_local_and_visible_only_after_capture(self):
        other = dict(BASE, notice="CN002")
        conflict = dict(BASE, captured=END, whole_value=5)
        rows = [BASE, conflict, other]
        visible = analyse(rows, END, "2025-06-30")
        self.assertTrue(visible["capture_cutoff_before_publication_cutoff"])
        self.assertEqual([r["dated_value"] for r in visible["contracts"]], ["100000.00"]*2)
        a, b = analyse(rows, END, END)["contracts"]
        self.assertIn("conflicting_observations", a["review"])
        self.assertIsNone(a["dated_value"])
        self.assertEqual(b["dated_value"], "100000.00")

    def test_hold_chain(self):
        for rows, reason in [([A1],"missing_original"), ([BASE,A2],"gap_or_order"),
                             ([BASE, A1, dict(A2, amendment_published=A1["amendment_published"])],"same_day_versions"),
                             ([BASE, dict(A1, original_published="2025-06-19")],"inconsistent_original_dates")]:
            c = first(*rows)
            self.assertIn(reason, c["review"])
            self.assertFalse(c["observed_changes"])
            self.assertIsNone(c["latest_dated"])

    def test_reject_invalid(self):
        for overrides in [dict(parent="CN002"), dict(parent=None), dict(currency="NZD"), dict(source=""),
                          dict(amendment_published="01/07/2025"), dict(amendment_published="2025-07-04"),
                          dict(amendment_published="2025-06-01"), dict(captured="2025-06-31"),
                          *[dict(whole_value=v) for v in ("NaN",None,False,-1,"0.001","1,000")]]:
            with self.assertRaises(ValueError):
                first(BASE, dict(A1, **overrides))

    def test_master_ignores_derived_record_date(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"austender_master.csv"
            path.write_text("CN ID,Parent CN ID,Publish Date,Amendment Publish Date,Value,Source File,Record Date\n"
                            "CN001,,2025-06-20,,100000.0,week1.xlsx,2025-06-20\n"
                            "CN001-A1,CN001,2025-06-20,,120000,week2.xlsx,2025-06-20\n", encoding="utf-8-sig")
            with self.assertRaises(ValueError):
                read(path)
            rows, digest = read(path, END)
            self.assertEqual(len(digest), 64)
            self.assertEqual(first(*rows)["dated_value"], "100000.00")
            self.assertEqual(first(*rows)["undated"][0]["notice"], "CN001-A1")
            path = path.with_suffix(".json")
            path.write_text(json.dumps({"currency":"NZD", "observations":[BASE]}))
            with self.assertRaises(ValueError):
                read(path)


if __name__ == "__main__":
    unittest.main()
