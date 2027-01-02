"""Dedicated-only experimental real-PDF and TSV replay assertions."""
import contextlib, io, json, tempfile, unittest
from pathlib import Path
from sole_long_probe_v5 import main
from bulk_salary_only import REPORT_COLUMNS

def compare_rows(old,new):
    assert len(old)==len(new)==60
    counts=[]
    for i in range(3):
        fixed=controls=prior_hold=0
        for left,right in zip(old,new):
            case=right['case'];assert case==left['case']
            field='mortgage_claim_count' if case['tag']=='G35' else 'mortgage_possible_credit'
            warning='AMBIGUOUS_'+field
            o,n=left['stages'][i],right['stages'][i]
            if case['expected']:
                assert right['field'] is None and warning in right['warnings'],case
                assert (o['STATUS'],o['REFERENCE_LIMIT'])==('PROVISIONAL','109000'),(case,o)
                assert (n['STATUS'],n['REFERENCE_LIMIT'])==('HOLD',''),(case,n)
                assert warning.upper() in n['EDIT_WARNINGS'],(case,n)
                assert all(n[k]=='' for k in ('FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS)),case
                fixed+=1
            else:
                assert left==right,(case,left,right)
                if n['STATUS']=='HOLD':prior_hold+=1
                else:controls+=1
        counts.append(dict(stage=i,false_provisional_to_hold=fixed,unchanged_provisional=controls,unchanged_prior_hold=prior_hold))
    return counts

class SoleLongHousingReview(unittest.TestCase):
    def test_scope_and_editor(self):
        with tempfile.TemporaryDirectory() as d:
            result=Path(d)/'probe.json'
            with contextlib.redirect_stdout(io.StringIO()):main(result)
            rows=json.loads(result.read_text());self.assertEqual(len(rows),60)
            for entry in rows:
                case=entry['case'];field='mortgage_claim_count' if case['tag']=='G35' else 'mortgage_possible_credit'
                warning='AMBIGUOUS_'+field
                self.assertEqual(warning in entry['warnings'],case['expected'],case)
                if case['expected']:
                    self.assertIsNone(entry['field'],case)
                    for stage in entry['stages']:
                        self.assertEqual((stage['STATUS'],stage['REFERENCE_LIMIT']),('HOLD',''),case)
                        self.assertIn(warning.upper(),stage['EDIT_WARNINGS'],case)
                        self.assertTrue(all(stage[k]=='' for k in ('FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS)),case)

if __name__=='__main__':unittest.main()
