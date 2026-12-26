"""Synthetic AusTender controls. Run with python3 -B test_notice_history.py."""
import json
from itertools import product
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

    def test_missing_then_recovered_by_capture_date(self):
        a3 = dict(A1, notice="CN001-A3", whole_value=150000,
                  amendment_published="2025-07-04", captured="2025-07-04")
        a4 = dict(a3, notice="CN001-A4", whole_value=125000,
                  amendment_published="2025-07-05", captured="2025-07-05")
        recovered = dict(A2, whole_value=165000, captured="2025-07-08")
        rows = [a3, recovered, BASE, a4, dict(a3, source="overlap"), A1]

        def at(publication, capture):
            return analyse(rows, publication, capture)["contracts"][0]

        partial = at("2025-07-05", "2025-07-05")
        self.assertIn("gap_or_order", partial["review"])
        self.assertIsNone(partial["dated_value"])
        self.assertEqual(partial["observed_changes"], [])
        steps = partial["observed_intervals"]
        self.assertEqual(len(steps), 3)
        self.assertEqual(len(partial["dated_versions"][2]["evidence"]), 2)
        self.assertEqual((steps[1]["previous"], steps[1]["notice"]), ("CN001-A1", "CN001-A3"))
        self.assertEqual([s["observed_change"] for s in steps], ["20000.00", "30000.00", "-25000.00"])
        self.assertEqual([s["amendment_change"] for s in steps], ["20000.00", None, "-25000.00"])
        self.assertEqual([s["missing_count"] for s in steps], [0, 1, 0])
        self.assertEqual(steps[1]["status"], "gap")
        self.assertEqual([s["direction"] for s in steps], ["increase", "increase", "decrease"])
        self.assertEqual(at(END, "2025-07-05")["dated_value"], "120000.00")
        full = at("2025-07-05", "2025-07-08")
        self.assertFalse(full["review"])
        self.assertEqual(full["dated_value"], "125000.00")
        self.assertEqual([s["amendment_change"] for s in full["observed_intervals"]],
                         ["20000.00", "45000.00", "-15000.00", "-25000.00"])
        self.assertEqual(at(END, "2025-07-08")["dated_value"], "165000.00")

    def test_archive_gap_can_straddle_publication_cutoff(self):
        a3 = dict(A1, notice="CN001-A3", whole_value=150000,
                  amendment_published="2025-07-04", captured="2025-07-04")
        recovered = dict(A2, whole_value=165000, captured="2025-07-08")
        rows = [BASE, A1, a3, recovered]
        def snapshot(capture):
            return analyse(rows, END, capture)["contracts"][0]

        self.assertEqual(snapshot(END)["captured_gaps"], [])
        partial = snapshot("2025-07-07")
        self.assertEqual(partial["captured_gaps"], [
            dict(first_missing="CN001-A2", last_missing="CN001-A2", missing_count=1)])
        self.assertEqual(partial["dated_value"], "120000.00")
        self.assertEqual([s["notice"] for s in partial["observed_intervals"]], ["CN001-A1"])
        full = snapshot("2025-07-08")
        self.assertEqual(full["captured_gaps"], [])
        self.assertEqual(full["dated_value"], "165000.00")
        self.assertEqual(first(BASE, A1, dict(A2, amendment_published=None))["captured_gaps"], [])

    def test_reductions_zero_and_no_net_change(self):
        for value, delta, direction in [("75000.50", "-24999.50", "decrease"),
                                        ("0", "-100000.00", "decrease"),
                                        ("100000", "0.00", "unchanged")]:
            for row, missing in [(A1, 0), (A2, 1)]:
                c = first(dict(row, whole_value=value), BASE)
                s, = c["observed_intervals"]
                self.assertEqual(s["observed_change"], delta)
                self.assertEqual(s["amendment_change"], None if missing else delta)
                self.assertEqual(s["missing_count"], missing)
                self.assertEqual(s["direction"], direction)
                self.assertEqual(s["status"], "gap" if missing else "consecutive")
                self.assertEqual(bool(c["review"]), bool(missing))

    def test_multiple_missing_and_numeric_order(self):
        a10 = dict(A2, notice="CN001-A10")
        c = first(BASE, a10)
        self.assertEqual(c["captured_gaps"], [
            dict(first_missing="CN001-A1", last_missing="CN001-A9", missing_count=9)])
        s, = c["observed_intervals"]
        self.assertEqual(s["missing_count"], 9)
        self.assertIsNone(s["amendment_change"])
        self.assertEqual(first(BASE, A1, a10)["observed_intervals"][-1]["missing_count"], 8)
        self.assertEqual(first(BASE, dict(A1, notice="CN001-A9"), a10)
                         ["observed_intervals"][-1]["amendment_change"], "10000.00")

    def test_ambiguous_chains_do_not_emit_intervals(self):
        for rows in ([A1, A2], [BASE, A1, dict(A1, whole_value=99999)],
                     [BASE, A1, dict(A2, amendment_published=None)],
                     [BASE, A1, dict(A2, amendment_published=A1["amendment_published"])],
                     [BASE, A1, dict(A2, amendment_published="2025-06-30")],
                     [BASE, A1, dict(A2, original_published="2025-06-19")]):
            c = first(*rows)
            self.assertTrue(c["review"])
            self.assertEqual(c["observed_intervals"], [])
        # A2 is dated before A1, even though the publication cutoff hides A1.
        c = analyse([BASE, A1, dict(A2, amendment_published="2025-06-30")],
                    "2025-06-30", END)["contracts"][0]
        self.assertEqual(c["observed_intervals"], [])

    def test_master_gap_and_decrease(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/"austender_master.csv"
            path.write_text("CN ID,Parent CN ID,Publish Date,Amendment Publish Date,Value,Source File,Record Date\n"
                            "CN002,,2025-06-20,,1,export.xlsx,2025-06-20\n"
                            "CN001-A3,CN001,2025-06-20,2025-07-03,95000,export.xlsx,2025-06-20\n"
                            "CN001,,2025-06-20,,100000,export.xlsx,2025-06-20\n"
                            "CN001-A1,CN001,2025-06-20,2025-07-02,120000,export.xlsx,2025-06-20\n",
                            encoding="utf-8-sig")
            rows, _ = read(path, END)
            c, other = analyse(rows, END, END, first_record=2)["contracts"]
            self.assertEqual(other["dated_value"], "1.00")
            self.assertEqual(c["dated_versions"][-1]["evidence"][0]["record"], 3)
            s = c["observed_intervals"][-1]
            self.assertEqual(s["observed_change"], "-25000.00")
            self.assertIsNone(s["amendment_change"])

    def test_all_five_position_histories(self):
        # 4**5 distinct histories, each replayed in both input orders.
        # Do not count missing trailing notices without a later endpoint.
        for amounts in product((None, 0, 100000, 150000), repeat=5):
            rows, last, expected = [BASE], 0, []
            for n, value in enumerate(amounts, 1):
                if value is None:
                    continue
                after = dict(A1, notice=f"CN001-A{n}", amendment_published=f"2025-06-{20+n}",
                             whole_value=value)
                net = f"{value - rows[-1]['whole_value']:.2f}"
                expected.append((rows[-1]["notice"], after["notice"], n-last-1, net,
                                 net if n == last+1 else None))
                rows.append(after)
                last = n
            incomplete = len(rows) != last + 1
            for order in (rows, rows[::-1]):
                c = first(*order)
                actual = [(s["previous"], s["notice"], s["missing_count"],
                           s["observed_change"], s["amendment_change"])
                          for s in c["observed_intervals"]]
                self.assertEqual(actual, expected, amounts)
                self.assertEqual(sum(g["missing_count"] for g in c["captured_gaps"]), last+1-len(rows))
                self.assertEqual(bool(c["review"]), incomplete, amounts)
                self.assertEqual(len(c["observed_changes"]), 0 if incomplete else last)
                self.assertEqual(c["dated_value"], None if incomplete else f"{rows[-1]['whole_value']:.2f}")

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
