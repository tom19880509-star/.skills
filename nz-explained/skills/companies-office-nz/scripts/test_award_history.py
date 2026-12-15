"""Local fixtures only. No network calls."""
import unittest
from datetime import date
from unittest.mock import patch
import cli


class History(unittest.TestCase):
    def setUp(self):
        self.z = '9429051628086'
        self.r = dict(nzbn=self.z, sourceRegister='COMPANY', entityTypeCode='LTD',
                      sourceRegisterUniqueIdentifier='8937069',
                      registrationDate='2023-09-25T22:04:39.000Z')
        self.c = dict(nzbn=self.z, entity_type='NZ Limited Company',
                      company_number='8937069', incorporation_date='26 Sep 2023')

    def check(self, day):
        return cli.award_review(self.z, date.fromisoformat(day), self.r, self.c)

    def test_nz_day_and_boundary(self):
        self.assertEqual(self.check('2021-08-17')['days_after_award'], 770)
        self.assertEqual(self.check('2023-09-26')['comparison'], 'same_day_review')
        self.assertEqual(self.check('2023-09-27')['comparison'], 'incorporated_earlier')

    def test_unmatched(self):
        for key, value in [('nzbn','9429031595681'),('sourceRegister','OTHER'),
                           ('entityTypeCode','Y'),('sourceRegisterUniqueIdentifier','8441363'),
                           ('registrationDate','2023-09-26'),('registrationDate','2023-09-25T10:00:00+1200')]:
            with self.subTest(key=key),patch.dict(self.r,{key:value}):
                self.assertIsNone(self.check('2021-08-17')['days_after_award'])

    def test_ambiguous_dates_and_name_changes(self):
        self.c['previous_names']=['A (from 27 Sep 2023 to 29 Sep 2023)',
                                  'B (from 29 Sep 2023 to 29 Sep 2023)','other entry']
        self.assertEqual(self.check('2023-09-28')['historical_name_candidates'],self.c['previous_names'][:1])
        edge=self.check('2023-09-29')
        self.assertEqual(len(edge['boundary_names']),2)
        self.assertEqual(edge['historical_name_candidates'],[])
        self.assertEqual(edge['unparsed_names'], ['other entry'])

    def test_lookup_guard(self):
        with patch.object(cli.nzfetch, 'fetch_json') as get:
            for z in ('9.42905E+12','9429051628085',' 9429051628086'):
                with self.assertRaises(SystemExit): cli.registry_record(z)
            get.assert_not_called()
            get.return_value={'nzbn':'9429031595681'}
            with self.assertRaises(SystemExit): cli.registry_record(self.z)
            get.return_value=dict(self.r,phone='not for output')
            self.assertNotIn('phone', cli.registry_record(self.z))

    def test_no_legacy_change(self):
        html='<h1>Name <span class="entityIdentifier">(1)</span></h1>'
        html+='<div class="previousNames"><label>A &amp; B (from 01 Jan 2011 to 02 Jan 2011)</label><br></div>'
        with patch.object(cli,'get_html',return_value=html):
            self.assertNotIn('previous_names',cli.fetch_entity('1'))
            self.assertEqual(cli.fetch_entity('1', history=True)['previous_names'],['A & B (from 01 Jan 2011 to 02 Jan 2011)'])


if __name__=='__main__':
    unittest.main()
