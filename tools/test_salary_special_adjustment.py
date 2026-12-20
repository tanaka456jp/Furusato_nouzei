"""Synthetic review only; no taxpayer documents, Excel process or tax approval."""
import re
import unittest
from pathlib import Path

from audit_salary_donation_limit import (
    independent_family_salary_adjustment as adjustment,
    independent_nta_fifth_table_salary_income as salary,
)


class ConfirmedSalaryAdjustment(unittest.TestCase):
    def test_both_income_years_and_boundaries(self):
        for year in (2025, 2026):
            for amount, expected in ((8_499_999,0),(8_500_000,0),(8_500_001,1),
                                     (8_500_010,1),(8_500_011,2),(9_000_000,50_000),
                                     (9_999_991,150_000),(10_000_000,150_000),
                                     (10_000_001,150_000),(20_000_000,150_000)):
                for young, disability in ((True,False),(False,True),(True,True),
                                          (True,None),(None,True)):
                    with self.subTest(year=year,amount=amount,young=young,disability=disability):
                        got=adjustment(year,amount,has_eligible_under23=young,
                                       verified_special_disability=disability)
                        self.assertEqual(got,expected)
        for year in (2025,2026):
            gross=9_000_000
            self.assertEqual(salary(year,gross) -
                             adjustment(year,gross,has_eligible_under23=False,
                                        verified_special_disability=True), 7_000_000)

    def test_unknown_is_not_a_confirmed_zero(self):
        for young, disability in ((None,None),(False,None),(None,False)):
            self.assertEqual(adjustment(2026,8_500_000,has_eligible_under23=young,
                                        verified_special_disability=disability),0)
            with self.subTest(young=young,disability=disability), self.assertRaisesRegex(
                    ValueError,"UNVERIFIED_ADJUSTMENT_ELIGIBILITY"):
                adjustment(2026,9_000_000,has_eligible_under23=young,
                           verified_special_disability=disability)
        self.assertEqual(adjustment(2026,9_000_000,has_eligible_under23=False,
                                    verified_special_disability=False),0)

    def test_nonboolean_evidence_and_unapproved_year_do_not_qualify(self):
        for year, gross, young, disability in (
                (2027,9_000_000,False,True),(2026,9_000_000,True,1),
                (2026,9_000_000,0,True),(2026,-1,False,True),
                (2026,20_000_001,True,False),(2026,9_000_000.0,True,False),
                (2026,9_000_000,False,"特別障害者")):
            with self.subTest(year=year,gross=gross,young=young,disability=disability), \
                 self.assertRaises(ValueError):
                adjustment(year,gross,has_eligible_under23=young,
                           verified_special_disability=disability)

    def test_source_and_person_reset_clear_attestation_not_formula(self):
        src = (Path(__file__).resolve().parents[1] / "vba" / "TaxLawUpdater.bas").read_text(encoding="utf-8-sig")
        def procedure(name):
            result = re.search(r"(?ms)^(?:Public|Private) Sub " + name + r"\([^\n]*\).*?^End Sub$", src)
            self.assertIsNotNone(result, name)
            return result[0]
        imported = procedure("ImportWithholding")
        self.assertIn('extra.Range("B50").ClearContents', imported)
        self.assertIn('extra.Range("B45:B49").ClearContents', imported)
        self.assertIn('extra.Range("B41").ClearContents', imported)
        self.assertNotIn('extra.Range("B51").ClearContents', imported)
        reset = procedure("ResetSingleCaseInputs")
        self.assertIn('.Range("B40,B43:B44,B45:B50").ClearContents', reset)
        self.assertNotIn('B45:B51', reset)
        self.assertIn('ResetSingleCaseInputs', procedure("NewCase"))
        self.assertIn('ResetSingleCaseInputs', procedure("LoadBatchPersonForSimulation"))
