"""Synthetic year-end slip consistency. No document or executable is opened."""
import unittest
from pathlib import Path
from unittest.mock import patch
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows
from test_source_basic_reference import evidence, withholding

CODE = "SALARY_REFERENCE_NOT_RECONCILED"


class SourceSalaryTableTest(unittest.TestCase):
    def test_zero_withholding_not_enough_to_validate_g05_or_set_zero(self):
        for year,gross,basic in ((2025,1_650_000,950_000),(2026,1_740_000,1_040_000)):
            for recorded in (999_999,1_000_000,1_000_001,1_050_000):
                e=evidence(year,gross,recorded,basic,100_000,0)
                for target in range(year,2027):
                    r=make_automatic_reference(e,target)
                    if recorded==1_000_000:
                        self.assertEqual(r["status"],"AUTO_REFERENCE")
                        self.assertGreater(r["limit"],0)
                        if target==year: self.assertEqual(r["limit"],11_000)
                    else: self.assertEqual(r,{"status":"HOLD","reason":CODE})

    def test_r8_transition_rows_and_850m_boundary_inclusive(self):
        # NTA year-end salary table: flat exceptions, ordinary bands and upper seam.
        for gross,salary in ((740_999,0),(741_000,1_000),(2_190_999,1_450_999),
                             (2_191_000,1_451_000),(2_192_999,1_451_000),
                             (2_193_000,1_453_000),(2_195_999,1_453_000),
                             (2_196_000,1_456_000),(2_199_999,1_456_000),
                             (2_200_000,1_460_000),(3_599_999,2_437_200),
                             (3_600_000,2_440_000),(6_599_999,4_836_800),
                             (6_600_000,4_840_000),(8_499_999,6_549_999),
                             (8_500_000,6_550_000)):
            basic=1_040_000 if salary<=4_890_000 else 670_000
            s=100_000; tax=withholding(salary,s+basic)
            for delta in (0,1):
                e=evidence(2026,gross,salary+delta,basic,s,tax)
                r=make_automatic_reference(e,2026)
                if delta: self.assertEqual(r,{"status":"HOLD","reason":CODE})
                else: self.assertEqual(r["status"],"AUTO_REFERENCE",(gross,r))

    def test_positive_source_tax_matching_prior_year_table_and_other_gates(self):
        e=evidence(2026,6_500_000,4_760_000,1_040_000,900_000,188_300)
        self.assertEqual(make_automatic_reference(e,2026)["limit"],87_000)
        e["fields"]["salary_reference"]+=1
        self.assertEqual(make_automatic_reference(e,2026),{"status":"HOLD","reason":CODE})
        e["fields"]["salary_reference"]-=1; e["fields"]["income_tax_withheld"]+=100
        self.assertEqual(make_automatic_reference(e,2026)["reason"],"SOURCE_TAX_NOT_RECONCILED")
        e=evidence(2025,1_740_000,1_090_000,950_000,200_000,0)
        self.assertEqual(make_automatic_reference(e,2026)["status"],"AUTO_REFERENCE")
        e["fields"]["salary_reference"]=1_000_000   # correct for R8, wrong for this R7 slip
        self.assertEqual(make_automatic_reference(e,2026),{"status":"HOLD","reason":CODE})
        self.assertEqual(make_automatic_reference(e,2027)["reason"],"TARGET_YEAR_UNAPPROVED")

    def test_g73_out_of_scope_never_transforms_to_salary_assumption(self):
        for gross,income,basic in ((1_740_000,1_000_000,1_040_000),(8_500_000,6_550_000,670_000)):
            for bad in (True,False,"0",None,-1,1,100,0.0):
                e=evidence(2026,gross,income,basic,100_000,withholding(income,basic+100_000))
                e["fields"]["income_adjustment"]=bad
                self.assertEqual(make_automatic_reference(e,2026),{"status":"HOLD","reason":CODE})
            for add in ({},{"income_adjustment":0}):
                e=evidence(2026,gross,income,basic,100_000,withholding(income,basic+100_000))
                e["fields"].update(add);self.assertEqual(make_automatic_reference(e,2026)["status"],"AUTO_REFERENCE")
        # This patch does not take ownership of the >8.5m adjustments; a
        # separately supported higher salary with zero adjustment remains valid.
        e=evidence(2026,8_500_001,6_550_001,620_000,900_000,withholding(6_550_001,1_520_000))
        self.assertEqual(make_automatic_reference(e,2026)["status"],"AUTO_REFERENCE")

    def test_observed_hold_survives_real_reporting_join_and_healthy_sibling(self):
        valid=evidence(2026,1_740_000,1_000_000,1_040_000,100_000,0)
        mismatch=evidence(2026,1_740_000,1_050_000,1_040_000,100_000,0)
        with patch("withholding_reader.pdf_page_count",return_value=2), \
             patch("withholding_reader.extract",side_effect=[mismatch,valid]):
            rows=all_page_rows(Path("synthetic.pdf"),target_year=2026)
        self.assertEqual([(r["STATUS"],r["REASON"],r["REFERENCE_LIMIT"]) for r in rows],
                         [("HOLD",CODE,""),("PROVISIONAL","AUTO_SOURCE_ASSUMPTION",11_000)])
        self.assertEqual(rows[0]["FILING_LIMIT"],"")

if __name__ == "__main__":
    unittest.main()
