"""Controls for independently declared query windows."""
import unittest
from archive_coverage import check


def run(rows):
    return check("source,start,end,rows,cap\n" + rows, "2024-02-28", "2024-03-01")


class Coverage(unittest.TestCase):
    def test_overlap_and_missing(self):
        result = run("x,2024-02-27,2024-02-28,0,50\ny,2024-02-28,2024-02-28,1,\nz,2024-03-01,2024-03-01,50,50")
        self.assertEqual(result["covered_days"], 2)
        self.assertEqual(result["missing"], ["2024-02-29"])
        self.assertEqual(result["overlap"], {"2024-02-28":["x","y"]})
        self.assertEqual(result["outside_range"], ["x"])
        self.assertEqual(result["at_or_over_cap"], ["z"])
        self.assertEqual(result["cap_unspecified"], ["y"])

    def test_empty_export_vs_missing(self):
        self.assertEqual(run("")["covered_days"], 0)
        self.assertEqual(run("x,2024-02-28,2024-03-01,0,10")["covered_days"], 3)

    def test_invalid(self):
        good = "x,2024-02-28,2024-03-01,0,10"
        for bad in (good+"\n"+good,good[:-2]+"0",good.replace(",0,",",,"),
                    good.replace("02-28","02-30"), good.replace("02-28","03-02")):
            with self.assertRaises(ValueError):
                run(bad)


if __name__ == "__main__":
    unittest.main()
