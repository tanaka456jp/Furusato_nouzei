"""Candidate regression against actual synthetic PDFs and two TSV replays."""
import contextlib, io, json, tempfile, unittest
from pathlib import Path
from long_housing_probe import main
from bulk_salary_only import REPORT_COLUMNS

class LongHousingReview(unittest.TestCase):
    def test_bounded_same_row_long_fragments(self):
        with tempfile.TemporaryDirectory(prefix="long-housing-review-") as d:
            p=Path(d)/"results.json"
            with contextlib.redirect_stdout(io.StringIO()):main(p)
            data=json.loads(p.read_text())
            self.assertEqual(len(data),32)
            for item in data:
                i=item['initial'];key=(i['tag'],i['name'])
                stages=[i,*item['rounds']]
                if i['expected'] is True:
                    field='mortgage_claim_count' if i['tag']=='G35' else 'mortgage_possible_credit'
                    warn='AMBIGUOUS_'+field
                    self.assertIsNone(i['field'],key)
                    self.assertIn(warn,i['warnings'],key)
                    for stage in stages:
                        self.assertEqual((stage['status'],stage['limit']),('HOLD',''),key)
                        self.assertIn(warn.upper(),stage['edit_warnings'],key)
                        self.assertTrue(all(stage['row'][k]=='' for k in ('FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS)),key)
                elif i['expected'] is False:
                    for stage in stages:self.assertEqual((stage['status'],stage['limit']),('PROVISIONAL','109000'),key)
                else:
                    # Missing exact code: no newly claimed ownership or inferred amount.
                    # These two particular synthetic fixtures were already HOLD.
                    for stage in stages:self.assertEqual((stage['status'],stage['limit']),('HOLD',''),key)

if __name__=='__main__':unittest.main()
