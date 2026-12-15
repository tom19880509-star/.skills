"""Synthetic regression cases for the standalone NZ Explained adaptations."""
import datetime
import runpy
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

def cli(name):
    return runpy.run_path(str(Path(__file__).parent / "skills" / name / "scripts" / "cli.py"))

class PublicSourceTests(unittest.TestCase):
    def test_overview(self):
        g = cli("gets-procurement-nz")
        result = g["parse_detail"](
            '<span class="legend">Overview</span><p>Inspect the bridge.</p>'
            '<span class="legend">RFx Outcome</span><p>Awarded to Example Ltd.</p>',
            'https://www.gets.govt.nz/ExternalTenderDetails.htm?id=123456')
        self.assertEqual(result["overview"],"Inspect the bridge.")
        self.assertEqual(result["outcome"],"Awarded to Example Ltd.")

    def test_keyword_before_limit(self):
        fn = cli("gets-procurement-nz")["cmd_tenders_list"]
        sample = [{"title":"Hill"},{"title":"Bridge"}]
        results = []
        with patch.dict(fn.__globals__, get_open_tenders=lambda n,t:sample[:n],
                        output_records=lambda d,j:results.extend(d["records"])):
            fn(SimpleNamespace(status="open",page=1,limit=1,timeout=1,keyword="bridge",json=True))
        self.assertEqual(results,[sample[1]])

    def test_director_periods(self):
        fn = cli("companies-office-nz")["fetch_directors"]
        synthetic = ('<h1>EXAMPLE LTD <span class="entityIdentifier">(12345)</span></h1>'
            '<div id="directorsPanel"><td class="director">'
            '<div><label>Full legal name:</label>Example Director</div>'
            '<div><label for="appointmentDate">Appointment Date:</label>01 Mar 2024</div>'
            '<div><label for="ceasedDate">Ceased Date:</label>05 Mar 2024</div>'
            '</td></div>Generated on')
        with patch.dict(fn.__globals__,get_html=lambda url:synthetic):
            for day,expected in [(1,"boundary_or_unknown"),(2,"in_recorded_period"),
                                 (5,"boundary_or_unknown"),(6,"outside")]:
                result = fn("12345",datetime.date(2024,3,day))
                self.assertEqual(result["directors"][0]["at_date"],expected)

if __name__=="__main__":
    unittest.main()
