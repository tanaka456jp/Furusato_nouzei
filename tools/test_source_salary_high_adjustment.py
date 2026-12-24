"""G05/G73 arithmetic only; not proof of family eligibility or a real ceiling."""
from decimal import Decimal,ROUND_CEILING
from pathlib import Path
import unittest
from unittest.mock import patch
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows
from test_source_basic_reference import evidence

CODE="SALARY_REFERENCE_NOT_RECONCILED"
MISSING=object()


def make(y,g,a,raw=MISSING):
    income=g-1_950_000-(0 if a is MISSING or type(a) is not int else a)
    if raw is not MISSING:income=raw
    b=(580_000 if y==2025 else 620_000) if income>6_550_000 else (630_000 if y==2025 else 670_000)
    social=1_200_000
    taxable=(income-b-social)//1000*1000
    for upper,rate,offset in ((6_950_000,20,427500),(9_000_000,23,636000),(18_000_000,33,1536000)):
        if taxable<=upper:
            tax=(max(0,taxable*rate//100-offset)*1021)//100000*100;break
    else:raise ValueError("outside test scope")
    e=evidence(y,g,income,b,social,tax)
    if a is not MISSING:e['fields']['income_adjustment']=a
    return e


class HighSalaryArithmeticTests(unittest.TestCase):
    def test_full_exact_or_no_adjustment_at_threshold_and_cap(self):
        for y in (2025,2026):
            for g in (8_500_001,8_500_009,8_500_010,8_500_011,9_000_000,9_999_998,9_999_999,10_000_000,10_000_001,19_999_999,20_000_000):
                f=int((Decimal(min(10_000_000,g)-8_500_000)/10).to_integral_value(rounding=ROUND_CEILING))
                for a in (MISSING,0):
                    r=make_automatic_reference(make(y,g,a),y)
                    self.assertEqual(r['status'],'AUTO_REFERENCE',(y,g,a,r))
                    self.assertIn('SALARY_ONLY_ASSUMED',r['reason'])
                # Arithmetic alone cannot establish family eligibility.
                for unknown in (0,MISSING):
                    e=make(y,g,f)
                    if unknown is MISSING: del e['fields']['under16_count']
                    self.assertEqual(make_automatic_reference(e,y),
                        {'status':'HOLD','reason':'SALARY_ADJUSTMENT_FAMILY_REVIEW'})
                valid=make(y,g,f)
                valid['fields']['under16_count']=1
                r=make_automatic_reference(valid,y)
                self.assertEqual(r['status'],'AUTO_REFERENCE',(y,g,f,r))
                self.assertEqual(r['salary_income'],g-1_950_000-f)
                self.assertIn('UNDER23_SALARY_ADJUSTMENT_ASSUMED',r['reason'])
                for a in {f+1,f-1,150_001,42} - {0,f}:
                    self.assertEqual(make_automatic_reference(make(y,g,a),y),{'status':'HOLD','reason':CODE})
                for a,raw in ((MISSING,g-1_950_000-f),(0,g-1_950_000-f),(f,g-1_950_000)):
                    self.assertEqual(make_automatic_reference(make(y,g,a,raw),y),{'status':'HOLD','reason':CODE})

    def test_no_new_source_or_target_entitlement_from_arithmetic(self):
        for a in (True,False,'50000',None,50_000.0,-1):
            self.assertEqual(make_automatic_reference(make(2026,9_000_000,a),2026),{'status':'HOLD','reason':CODE})
        e=make(2025,9_000_000,150_000)
        self.assertEqual(make_automatic_reference(e,2026),{'status':'HOLD','reason':CODE})
        e=make(2026,9_000_000,50_000);e['fields']['under16_count']=1;e['fields']['income_tax_withheld']+=100
        self.assertEqual(make_automatic_reference(e,2026)['reason'],'SOURCE_TAX_NOT_RECONCILED')
        self.assertEqual(make_automatic_reference(make(2026,20_000_001,0),2026)['reason'],'INVALID_INCOME_OR_DEDUCTIONS')

    def test_batch_does_not_revive_unavailable_maximum_but_keeps_valid_sibling(self):
        no=make(2026,9_000_000,0);unknown=make(2026,9_000_000,50_000)
        ok=make(2026,9_000_000,50_000);ok['fields']['under16_count']=1
        wrong=make(2026,9_000_000,150_000)
        with patch('withholding_reader.pdf_page_count',return_value=4), patch('withholding_reader.extract',side_effect=[wrong,no,unknown,ok]):
            rows=all_page_rows(Path('synthetic.pdf'),2026)
        self.assertEqual((rows[0]['STATUS'],rows[0]['REASON'],rows[0]['REFERENCE_LIMIT']),('HOLD',CODE,''))
        self.assertEqual((rows[2]['STATUS'],rows[2]['REFERENCE_LIMIT'],rows[2]['FILING_LIMIT']),('HOLD','',''))
        self.assertEqual(rows[2]['REASON'],'SALARY_ADJUSTMENT_FAMILY_REVIEW')
        self.assertEqual([rows[1]['STATUS'],rows[3]['STATUS']],['PROVISIONAL','PROVISIONAL'])
        self.assertGreater(rows[1]['REFERENCE_LIMIT'],rows[3]['REFERENCE_LIMIT'])


if __name__ == "__main__":
    unittest.main(verbosity=2)
