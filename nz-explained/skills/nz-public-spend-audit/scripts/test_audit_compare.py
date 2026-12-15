"""Offline boundaries and counterexamples for audit_compare.py."""
import csv
from datetime import date
from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from audit_compare import bands, snapshots, valid_nzbn

class Controls(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def write(self, name, rows):
        file = self.folder/name
        with file.open("w",newline="",encoding="utf-8") as stream:
            csv.writer(stream).writerows(rows)
        return file

    def test_bands_and_complete_ids(self):
        f=self.write("awards.csv",[["FY","page","ref","description","supplier","NZD","created"],
           [2025,1,"001-TPS","One","AA",295000,"2025-01-01"],
           [2025,1,"002 TPS","Two","AA",295000,"2025-02-01"],
           [2025,2,"003- TPS","Three","BB",295000,"2025-02-02"],
           [2025,2,"004-TPS","Four","BB",300000,"2025-02-03"],
           [2025,2,"005-PWP","Five","CC",299000,"2025-02-03"],
           [2025,2,"006-TPS","Six","CC (USD)",299000,"2025-02-03"],
           [2024,2,"007-TPS","Seven","AA",295000,"2025-01-02"],
           [2025,2,"008-TPS","Eight","AA",295000,"2025-03-05"]])
        a=bands(f,"TPS")
        self.assertEqual([b["rows"] for b in a["pooled"]["bands"]],[0,4,1,0])
        self.assertAlmostEqual(a["pooled"]["bands"][1]["hhi"],.625)
        self.assertIsNone(a["pooled"]["bands"][0]["hhi"])
        self.assertEqual(len(a["candidate_pairs"]),1)
        self.assertEqual(a["candidate_pairs"][0]["refs"],["001-TPS","002 TPS"])
        self.assertEqual(a["candidate_pairs"][0]["gap_days"],31)
        self.assertEqual(a["skipped"],{"check_currency":[6],"check_fy":[7]})

    def test_raw_id(self):
        self.assertTrue(valid_nzbn("9400000000009"))
        for x in ("9400000000008","9.4000E+12","9400000000009 ","0000000000000",""):
            self.assertFalse(valid_nzbn(x))

    def test_repetitions_cutoff_and_unknowns(self):
        header=["RFx ID","Supplier NZBN","Business Name","Full Address","Country","Website","Report Date"]
        manifest=[["capture_utc","file","sha256"]]
        for n,(report,number,label) in enumerate([("20240101","9400000000009","Alpha"),
                ("20240201","9.4E+12","9.4E+12"),("20240201","9.4E+12","9.400E+12"),
                ("20240401","9400000000016","Omega")],1):
            r=[["01",number,label,"","NZ","",report],["02",number,"B","","NZ","",report],
               ["02",number,"C","","NZ","",report]]
            f=self.write(str(n)+".csv",[header]+(r[::-1] if n==3 else r))
            manifest.append([f"20240{n}02000000",f.name,sha256(f.read_bytes()).hexdigest()])
        path=self.write("manifest.csv",manifest)
        early=snapshots(path,date(2024,2,28))
        self.assertEqual(early["selected_capture"],"20240202000000")
        self.assertIsNone(early["adjacent"][0]["nzbn_changes"])
        late=snapshots(path,date(2024,4,2))
        self.assertEqual(late["distinct_reports"],3)
        self.assertEqual(late["captures"][2]["same_report_control"]["exponent_label_only_rfx"],["01"])
        self.assertEqual(late["non_adjacent_number_checks"][0]["nzbn_changes"],1)
        self.assertEqual(late["non_adjacent_number_checks"][0]["multi_excluded"],1)
        with self.assertRaises(ValueError):
            snapshots(self.write("duplicate.csv",manifest+[manifest[1]]),date(2024,5,1))
        f.write_text(f.read_text()+"\n")
        with self.assertRaises(ValueError):
            snapshots(path,date(2024,5,1))

if __name__=="__main__":
    unittest.main()
