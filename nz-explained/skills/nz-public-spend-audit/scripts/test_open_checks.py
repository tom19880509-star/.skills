"""Small public/synthetic regression examples. No network or service credentials."""
import csv
import json
from pathlib import Path
import tempfile
import unittest

from open_checks import award_comment_changes, award_notices, QSV, at_values, bids, clauses, ocds, rfq, supplier_versions
from screen import settlement, awards


class Examples(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.p = Path(d.name)/"sample.csv"

    def put(self, rows):
        with self.p.open("w", encoding="utf-8",newline="") as out:
            csv.writer(out).writerows(rows)
        return self.p

    def test_comment_fields(self):
        header = ["RFx ID", "Award Type", "Comments", "Report Date"]
        first = [header,["1","Not Awarded","First\nline","20250410"],
                 ["","","",""],["2","Awarded","z","20250410"],["3","Not Awarded","abc","20250410"],
                 ["4","Awarded","y","20250410"],["5","Awarded","x","20250410"]]
        last = [header, ["2","Awarded"," \t","20260715"],["1","Not Awarded","NULL","20260715"],
                ["3","Awarded","NULL","20260715"],["4","Awarded","changed","20260715"]]
        earlier = self.p.with_name("old.csv")
        earlier.write_bytes(self.put(first).read_bytes())
        result = award_comment_changes(earlier, self.put(last), qsv=QSV.exists())
        self.assertEqual(result["status_changed"],1)
        self.assertEqual(result["earlier_only"],1)
        self.assertEqual(result["stable_status"]["Awarded | text -> text"],1)
        self.assertEqual([(x["earlier_record"],x["later_record"],x["later_kind"])
                          for x in result["missing_text"]],[(2,3,"NULL"),(4,2,"blank")])
        for invalid in [last+[last[1]],last+[["6","Awarded","","20250510"]],first,[header]]:
            with self.assertRaises(ValueError):
                award_comment_changes(earlier,self.put(invalid))


    def test_disclosure_checks(self):
        header = ["RFx ID","Posting Agency","Awarded Amount","Award Type","Comments","Report Date","RFx Type","Overview"]
        rows = [header]
        for n, text in enumerate(["", "No submissions", ""], 1):
            rows.append([str(n),"A",0,"Not Awarded",text,"20260715","RFP",""])
        rows.append(["4","B",0,"Not Awarded","","20260715","Award Notice","Successful Supplier: Z\n$123"])
        for n, value, comment in [(5,0,"Estimated $300"),(6,201,"Awarded to Q for $150"),
                (7,682741,"Awarded to S for $682, 741.35"),(8,2263710,"Awarded to QA for ~$2,300,000"),
                (9,20000,"Awarded to AB for $1.2m"),(10,1000,"Awarded to AB for $1,000.50"),
                (11,99,"Awarded to ABC for $1,037,800. Technical issues with GETS"),
                (12,54,"Awarded to Z for $804,226,67"),(13,55,"Awarded to XX for $10,000 - $20,000")]:
            rows.append([str(n),"B",value,"Awarded",comment,"20260715","RFP",""])
        details = [dict(source="GETS",kind="tender",rfx_id=str(n),outcome="No Winner "+s)
                   for n,s in enumerate(["This contract was awarded to XYZ","Not awarded to X",
                                         "We recommend the contract be awarded to X"],1)]
        for n, text in [(14,"Email response. The winner of this tender is: ABC Ltd."),
                        (15,"The winner of this tender is: TBC")]:
            rows.append([str(n),"B",0,"Not Awarded","","20260715","RFP",""])
            details.append(dict(source="GETS",kind="tender",rfx_id=str(n),outcome="No Winner "+text))
        target = self.p.with_suffix(".json")
        target.write_text(json.dumps(details))
        report = award_notices(self.put(rows),target)
        hits = {r["rfx"]:r["reasons"] for r in report["review"]}
        self.assertEqual(set(hits),{"1","4","5","6","11","14"})
        self.assertIn("award_notice_not_awarded",hits["4"])
        self.assertIn("check_submission_channel",hits["11"])
        self.assertEqual(report["matched_details"],5)
        with self.assertRaises(ValueError):
            award_notices(self.put(rows+[rows[1]]))
        with self.assertRaises(ValueError):
            award_notices(self.put([header[:-3]]))
        target.write_text(json.dumps(details+details))
        with self.assertRaises(ValueError):
            award_notices(self.put(rows),target)


    def test_award_not_invitation(self):
        rows = [["RFx ID","GETS opening (NZ)","GETS close (NZ)","RFx Type"]]
        for i, kind in enumerate(["Award Notice", "Notice of Information (Advance Notice) (NOI)", "Request for Quotations"]):
            rows.append([str(i),"2026-03-02 15:00","2026-03-04 15:00",kind])
        result = rfq(self.put(rows))
        self.assertEqual([x["rfx"] for x in result["rows"]], ["2"])
        self.assertEqual(len(result["excluded"]), 2)

    def test_rfq(self):
        opening = "2025-03-25 10:00"
        data = [["RFx ID","GETS opening (NZ)","GETS close (NZ)","Overview says OneDrive","No Overview"],
                ["1",opening,"2025-04-01 12:00","1","0"],
                ["2","2025-02-01 11:00","2025-02-16 11:00","0","0"],
                ["3",opening,"2025-03-01 10:00","0","0"],
                ["4","2025-09-15 10:00","2025-09-30 10:00","0","1"],
                ["5","2025-09-28 02:15","2025-09-30 10:00","0","0"]]
        r = rfq(self.put(data))
        self.assertEqual((r["checked"],r["under_threshold"],r["additional_mention"]),(3,2,["1"]))
        self.assertEqual(r["missing_mention_data"],["4"])
        self.assertEqual([x["rfx"] for x in r["excluded"]],["3","5"])
        with self.assertRaises(ValueError):
            rfq(self.put(data+[data[1]]))

    def test_suppliers(self):
        h = ["RFx ID","Supplier NZBN","Business Name","Full Address","Country","Website","Report Date"]
        def sample(i,name):
            return [i,"",name,"","NZ","","20260101"]
        first = self.put([h,sample(1,"ABC"),sample(2,"DEF"),sample(3,"ABC"),sample(3,"DEF")])
        second = self.p.with_name("later.csv")
        first.rename(second)
        self.put([h,sample(1,"DEF"),sample(2," DEF  "),sample(3,"DEF"),sample(3,"ABC")])
        r = supplier_versions(second,self.p)
        self.assertEqual((r["comparable_ids"],r["changed"],r["same_five_fields_elsewhere"]),(2,1,1))

    @unittest.skipUnless(QSV.is_file(), "optional qsvlite not installed")
    def test_qsv_labels(self):
        h = ["RFx ID","Supplier NZBN","Business Name","Full Address","Country","Website","Report Date"]
        def row(ref, name):
            return [ref, "", name, "private", "NZ", "", "20260101"]
        first = self.p.with_name("first.csv")
        self.put([h,row("01",'É, "Ltd"\nA'),row(1,"Name"),row(2,"A"),row(2,"B")]).rename(first)
        self.put([h,row(2,"C"),row(1," name "),row("01","N/A"),row(3,"Y")])
        result = supplier_versions(first,self.p,qsv=True)
        self.assertEqual(result.pop("qsv_label_check"),dict(matched=True,compared=2,changed=1,
                                                           all_groups_compared=3,all_groups_changed=2,
                                                           earlier_single_only=0,later_single_only=2))
        self.assertEqual(result["coverage"]["many_to_one"],1)
        self.assertEqual(result["coverage"]["new_single_absent"],1)
        self.assertEqual(result["multiple"]["rows"][0]["before_records"],[4,5])
        self.assertNotIn("private",json.dumps(result))
        self.assertEqual(result,supplier_versions(first,self.p))
        self.assertEqual(result["usable_name_changes"],0)
        self.assertEqual(supplier_versions(first,first,qsv=True)["qsv_label_check"]["changed"],0)
        with self.assertRaisesRegex(ValueError,"No shared"):
            supplier_versions(first,self.put([h,row(9,"A")]),qsv=True)

    @unittest.skipUnless(QSV.is_file(), "optional qsvlite not installed")
    def test_at_values(self):
        h = ["Contract Number", "Successful Supplier", "Contract Award Value (NZD as displayed)"]
        a, b = ["746-21-473-TTG", "A", "0"], ["746-21-473-TTG", "B", "7170"]
        first = self.p.with_name("first.csv")
        self.put([h,a,b]).rename(first)
        self.assertEqual(at_values(first,first)["rows"],[])
        result = at_values(first,self.put([h,b[:2]+["7171"],a]))
        self.assertEqual([(r["supplier"],r["before_value"],r["after_value"]) for r in result["rows"]],
                         [("B","7170","7171")])
        renamed = at_values(first,self.put([h,a,[b[0],"C",b[2]]]))
        self.assertEqual((renamed["rows"],renamed["unmatched_earlier_records"],
                          renamed["unmatched_later_records"]),([], [3], [3]))
        grouped = at_values(first,self.put([h,a,a]))
        self.assertEqual((grouped["multiple"]["count_only"],grouped["multiple"]["additions_only"]),(1,1))
        self.assertEqual(grouped["rows"],[])
        self.assertEqual(grouped["coverage"]["one_to_many"],1)
        hyphen = [a[0].replace("-", "\u2010"), "A", "0"]
        self.assertEqual(at_values(first,self.put([h,a,hyphen]))["multiple"]["changed"],1)
        self.assertEqual(at_values(first,self.put([h,hyphen,b]))["qsv_value_check"]["compared"],2)
        for other in (a[0].replace("-", "\u2013"), a[0]+"-2"):
            self.assertEqual(at_values(first,self.put([h,[other,"A","0"],b]))["unmatched_later_records"],[2])

    @unittest.skipUnless(QSV.is_file(), "optional qsvlite not installed")
    def test_at_aggregates_and_text_hints(self):
        h = ["Contract Number","Successful Supplier","Contract Award Value (NZD as displayed)",
             "Contract Description","Contract Create Date"]
        a = ["535-21-115-GS", "Demo L", "17", "Work", "2021-12-16"]
        b = [a[0], "Demo LIMITED", *a[2:]]
        c = [a[0], a[1], "33", "Other", a[-1]]
        first = self.p.with_name("first.csv")
        self.put([h,a,a,c]).rename(first)
        self.assertEqual(at_values(first,self.put([h,c,a,a]))["multiple"]["changed"],0)
        moved = at_values(first,self.put([h,c,b,b]))
        self.assertEqual(moved["multiple"]["changed"],1)
        self.assertEqual(moved["multiple"]["additions_only"],0)
        self.assertEqual(moved["text_review"]["unresolved_after_text_probe"],0)
        self.assertEqual(moved["unmatched_later_records"],[3,4])
        different = at_values(first,self.put([h,c,b,b[:3]+["Other",a[-1]]]))
        self.assertEqual(different["text_review"]["unresolved_after_text_probe"],1)

    def test_unknown_encoding(self):
        self.p.write_bytes(b"\xd0\xfa\xff")
        with self.assertRaisesRegex(ValueError,"Unverified non-UTF-8"):
            supplier_versions(self.p,self.p)

    def test_supplier_profile_controls(self):
        h = ["RFx ID","Supplier NZBN","Business Name","Full Address","Country","Website","Report Date"]
        def original(ref, name, addr, nzbn="9400000000009"):
            return [ref, nzbn, name, addr, "NZ", "", "20241008"]
        # Identical names, distinct old profiles. One address contains a physical line break.
        old = [original(i, "Old", "private\nsite" if i < 3 else "private office") for i in range(1,5)]
        before = self.p.with_name("before.csv")
        self.put([h]+old).rename(before)
        def compare(names):
            new = [[i,"9.4E+12",name,"","NZ","","20260224"] for i,name in names]
            return supplier_versions(before, self.put([h]+new))
        common = [(1,"Old"), (2," OLD "), (3,"New")]
        r = compare(common+[(4,"New")])
        control = r["profile_controls"]
        self.assertEqual((r["changed"],r["usable_name_changes"],control["contrasts"]),(2,2,1))
        self.assertEqual(control["groups"],dict(unchanged=1,one_new_label=1,mixed=0,unavailable=0))
        groups = control["examples"][0]["groups"]
        self.assertEqual([(t["rfx"],t["before_record"],t["after_record"]) for g in groups
                          for t in g["records"]], [(str(i),i+1,i+1) for i in range(1,5)])
        self.assertNotIn("private",json.dumps(r))
        self.assertFalse(r["rows"][0]["other_fields_equal"])
        mixed = compare(common+[(4,"Other")])["profile_controls"]
        self.assertEqual((mixed["groups"]["mixed"], mixed["contrasts"]), (1,0))
        for placeholder in ("-", "N/A", " n/a "):
            unavailable = compare(common[:2]+[(3,placeholder), (4,placeholder)])
            self.assertEqual((unavailable["placeholder_changes"],unavailable["usable_name_changes"]), (2,0))
            self.assertEqual(unavailable["profile_controls"]["contrasts"],0)
        for extra in ([],[(4,"New"),(4,"New")],[(4,"")],[(4,"null")],[(4,"1.5E+8")]):
            with self.subTest(extra=extra):
                r = compare(common+extra)
                self.assertEqual(r["profile_controls"]["groups"]["unavailable"],1)
                self.assertEqual(r["profile_controls"]["contrasts"],0)
                self.assertEqual(r["usable_name_changes"],1)
                self.assertEqual(r["excluded_name_changes"],int(len(extra)==1))
        for rows in (old[:2],old+[old[0]]):
            self.put([h]+rows).rename(before)
            limited = compare(common+[(4,"New")])["profile_controls"]
            self.assertEqual((limited["repeated_profiles"],limited["contrasts"]), (1,0))
        for invalid in ["9400000000008","9.400E+12",""]:
            self.put([h]+[[row[0],invalid,*row[2:]] for row in old]).rename(before)
            self.assertEqual(compare(common+[(4,"New")])["profile_controls"]["repeated_profiles"],0)

    def test_bids(self):
        rows = ["year market category rfx lot date bidder_id won bidder_count complete".split()]
        for i,(firms,winner) in enumerate([("ABC","A"),("ABC","B"),("ABC","C"),("AD","D")],1):
            for firm in firms:
                rows.append(["2025","NZ-AUK","pipes",str(i),1,f"2025-07-0{i}",firm,int(firm==winner),len(firms),1])
        r = bids(self.put(rows))
        ab = next(p for p in r["repeated_pairs"] if p["firms"]==["A","B"])
        self.assertEqual((ab["shared_lots"],ab["jaccard"],ab["wins"]["C"]),(3,0.75,1))
        for bad in (rows[:-1],rows+[rows[-1]],[rows[0]]+[r for r in rows[1:] if r[7]]):
            with self.assertRaises(ValueError):
                bids(self.put(bad))
        rows[1][-1] = 0
        with self.assertRaises(ValueError):
            bids(self.put(rows))

    def test_clauses(self):
        text = "The same standard public procurement document is repeated here for testing purposes"
        docs = [["doc","page","role","text"],["a",1,"source",text],["b",7,"source",text]]
        self.assertEqual(len(clauses(self.put(docs))["pairs"]),1)
        self.assertFalse(clauses(self.put(docs+[["t",1,"template",text]]))["pairs"])

    @unittest.skipUnless((Path(__file__).resolve().parent/"cardinal/ocdscardinal").is_file(), "optional Cardinal not installed")
    def test_ocds(self):
        r = {"ocid":"one","tender":{"numberOfTenderers":1,"procurementMethod":"open"}}
        w = {"ocid":"winner-only","awards":[{"status":"active","suppliers":[{"id":"S"}]}]}
        self.p.write_text(json.dumps(r)+"\n"+json.dumps(w)+"\n")
        self.assertEqual(ocds(self.p)["results"]["OCID"],{"one":{"R018":1.0}})
        self.p.write_text(json.dumps(r)+"\n"+json.dumps(r)+"\n")
        with self.assertRaises(ValueError):
            ocds(self.p)

    def test_legacy(self):
        h = "FY page ref description supplier NZD created".split()
        rows = [h]+[[25,1,f"AT{i}TPS","test order","Firm",v,"2025-01-03"] for i,v in enumerate(
            [294999,295000,299999,300000,304999,305000])]
        r = awards(self.put(rows),"TPS",300000,5000,365,[])
        self.assertEqual((r["low"],r["high"]),([2,3],[4,5]))
        data = [["posting","supplier","invoice","unit","NZD"],[1,"A","A1","site",100],
                [2,"B","B1","site",100],[3,"A","A1","site",-100]]
        self.assertFalse(settlement(self.put(data))["multiple_positive_claims"])


if __name__ == "__main__":
    unittest.main()
