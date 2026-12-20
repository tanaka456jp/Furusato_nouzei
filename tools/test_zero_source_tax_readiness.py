"""Synthetic source tax reconciliation; no actual slips or customer data."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import unittest

from automatic_slip_reference import make_automatic_reference
from audit_withholding_reconciliation import reconcile
from bulk_salary_only import all_page_rows

def fixture(*, withheld=0, deductions=1260000, gross=2000000,
            income=1260000, basic=1040000, social=220000):
    return {"year":2026,"format":"PDF_TEXT","warnings":[],
            "fields":{"salary_gross":gross,"salary_reference":income,
                      "deductions_reference":deductions,"basic_reference":basic,
                      "social_insurance":social,"income_tax_withheld":withheld},
            "municipality_hint":{"class":"STANDARD"}}

class ReconciledSourceTax(unittest.TestCase):
    def test_zero_can_have_positive_provisional_resident_cap(self):
        ev=fixture()
        self.assertEqual(reconcile(2026,ev["fields"])["source_tax"],"MATCH")
        r=make_automatic_reference(ev,2026)
        self.assertEqual(r["status"],"AUTO_REFERENCE")
        self.assertGreater(r["limit"],0)
        self.assertGreater(r["report_trace"]["R_RESIDENT_LEVY"],0)

    def test_mismatching_zero_or_nonzero_has_no_automatic_number(self):
        for ev in (fixture(withheld=100),fixture(withheld=0,deductions=1250000,social=210000)):
            with self.subTest(ev=ev):
                self.assertEqual(reconcile(2026,ev["fields"])["source_tax"],"MISMATCH")
                self.assertEqual(make_automatic_reference(ev,2026),
                    {"status":"HOLD","reason":"SOURCE_TAX_NOT_RECONCILED"})

    def test_batch_bad_row_does_not_stop_valid_row(self):
        with TemporaryDirectory() as td:
            path=Path(td)/"synthetic.pdf"
            with patch("withholding_reader.pdf_page_count",return_value=2),patch(
                "withholding_reader.extract",side_effect=[fixture(withheld=100),fixture()]):
                rows=all_page_rows(path,target_year=2026)
        self.assertEqual(rows[0]["STATUS"],"HOLD")
        self.assertEqual(rows[0]["REASON"],"SOURCE_TAX_NOT_RECONCILED")
        self.assertEqual(rows[0]["REFERENCE_LIMIT"],"")
        self.assertEqual(rows[1]["STATUS"],"PROVISIONAL")
        self.assertGreater(rows[1]["REFERENCE_LIMIT"],0)
