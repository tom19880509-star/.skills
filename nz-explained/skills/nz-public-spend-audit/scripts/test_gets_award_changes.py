"""Offline synthetic controls. Run with python3 -B test_gets_award_changes.py -v."""
import csv
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest

from gets_award_changes import compare

HEADER = ["RFx ID", "Award Type", "Awarded Date ", "Awarded Amount", "Posting Agency",
          "Title", "Reference Number", "Open Date", "Close Date", "Report Date"]


def row(ref, amount="1", day="20220331", status="Awarded", agency="Agency"):
    return [ref, status, day, amount, agency, "Two\nlines", "", "20210101", "20210110"]


class AwardChanges(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.folder = Path(d.name)

    def write(self, items, report="20221231", name="a", header=HEADER):
        path = self.folder/name
        with path.open("w", encoding="utf-8-sig", newline="") as f:
            out = csv.writer(f)
            out.writerow(header)
            for cells in items:
                out.writerow(cells+[report] if len(cells) == 9 else cells)
        return path

    def run_pair(self, before, after):
        return compare(self.write(before), self.write(after, "20231231", "b"))

    def test_totals_and_records(self):
        a = [row("01", "10.20"), [], row("1", "2.05"), row("2", "0"), row("3", "01.0")]
        b = [row("1", "1.95"), row("01", "10.40", "2022-04-01"), row("2", "50"), row("3")]
        r = self.run_pair(a, b)
        self.assertEqual(r["before"]["sha256"], sha256((self.folder/"a").read_bytes()).hexdigest())
        self.assertEqual(r["before"]["empty_records"], 1)
        self.assertEqual(r["displayed_amount_deltas"], dict(compared=4, changed=3, increased=2,
                         decreased=1, unchanged=1, net="50.10", absolute="50.30"))
        self.assertEqual(r["both_positive_deltas"]["net"], "0.10")
        self.assertEqual(r["zero_in_either"], 1)
        self.assertEqual(r["cross_calendar_quarter"], 1)
        change, reduced, _ = r["changes"]
        self.assertEqual((change["rfx"], change["records"], reduced["records"]), ("01", [2,3], [4,2]))
        self.assertEqual(change["quarters"], ["2022-Q1", "2022-Q2"])
        self.assertEqual(change["after"]["Awarded Date"], "2022-04-01")

    def test_unavailable_fields_are_independent(self):
        a = [row("1", day="03/04/2022"), row("2", "", ""), row("3", "NaN", "20220229"),
             row("4", day="20230101"), row("5", "NULL")]
        b = [row("1", "5"), row("2"), row("3"), row("4"), row("5", day="20220630")]
        r = self.run_pair(a, b)
        self.assertEqual((r["date_pairs"], r["amount_unavailable"]), (1, 3))
        self.assertEqual(r["issue_counts"], dict(before_date_blank=1, before_date_invalid=1,
                         before_date_unverified_slash=1, before_date_after_report=1,
                         before_amount_invalid=2, before_amount_blank=1))
        self.assertIsNone(r["changes"][0]["cross_calendar_quarter"])
        self.assertIsNone(r["changes"][1]["delta"])
        self.assertEqual(len(r["review_without_confirmed_change"]), 3)

    def test_status_and_identity(self):
        a = [row("1"), row("2"), row("3"), row("4", status="Not Awarded")]
        b = [row("1", "20", agency="Other"), row("2", status="Not Awarded"),
             row("4", "25", status="Not Awarded"), row("5")]
        r = self.run_pair(a, b)
        self.assertEqual((r["earlier_only"], r["later_only"], r["both_not_awarded"]), (1,1,1))
        self.assertEqual(r["status_changes"][0]["rfx"], "2")
        self.assertEqual(r["identity_review"][0]["changed_fields"], ["Posting Agency"])
        self.assertEqual((r["both_awarded"], r["matched"], r["changes"]), (1,0,[]))
        self.assertIsNone(r["displayed_amount_deltas"]["net"])

    def test_reject_unsafe_joins(self):
        a = self.write([row("1")])
        for items in ([row("1"), row("1")], [row("1",status="Unknown")], [row("")],
                      [row("1"), row("2")+["20230101"]], [row("1")+["03/04/2023"]], []):
            with self.assertRaises(ValueError):
                compare(a, self.write(items, "20231231", "b"))
        with self.assertRaises(ValueError):
            compare(a, a)
        with self.assertRaises(ValueError):
            compare(a, self.write([row("1")], "20231231", "b", HEADER+["Awarded Date"]))


if __name__ == "__main__":
    unittest.main()
