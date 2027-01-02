"""Synthetic independent golden checks: NTA No.1140, table (3), Kyoto resident table."""
import unittest

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import evaluate_page
from research_insurance_deductions import premium_deductions
from test_insurance_deductions import calculate_insurance, insurance, PREMIUM_KEYS


class R8MixedGeneralLife(unittest.TestCase):
    def verify(self, year, eligible, expected, resident, **premiums):
        paid = {key: 0 for key in PREMIUM_KEYS}
        paid.update(premiums)
        r = premium_deductions(year=year, premiums=paid, distinct_contracts=True,
                               under23_eligible=eligible)
        record = insurance(**paid, life_reference=expected,
                           no_2026_under23_life_exception_confirmed=not eligible)
        if eligible:
            record["verified_2026_under23_dependent"] = True
        checked = calculate_insurance(year=year, record=record)
        for model in (r, checked):
            self.assertEqual((model["national_life"], model["resident_life"]), (expected, resident))

    def test_old_threshold_and_combined_cap_plus_minus_one_yen(self):
        for new, old, n, r in (
            (30_000, 59_999, 60_000, 32_500),
            (30_000, 60_000, 60_000, 32_500),
            (30_000, 60_001, 60_000, 32_501),
            (19_998, 60_001, 59_999, 32_501),
            (19_999, 60_001, 60_000, 32_501),
            (20_000, 60_001, 60_000, 32_501),
            (1, 100_001, 50_001, 35_000),
            (0, 100_001, 50_000, 35_000),
        ):
            with self.subTest(new=new, old=old):
                self.verify(2026, True, n, r, new_life=new, old_life=old)

    def test_ordinary_prior_year_and_pension_never_take_enhanced_cap(self):
        for y in (2025, 2026):
            self.verify(y, False, 50_000, 35_000, new_life=30_000, old_life=100_000)
        self.verify(2026, True, 50_000, 35_000, new_pension=30_000, old_pension=100_000)

    def test_compound_above_100k_and_total_cap(self):
        self.verify(2026, True, 110_000, 70_000, new_life=30_000, old_life=100_000,
                    care=100_000, new_pension=10_000)
        self.verify(2026, True, 120_000, 70_000, new_life=30_000, old_life=100_000,
                    care=100_000, new_pension=100_000, old_pension=100_000)

    def test_incorrect_lower_reference_and_unknown_eligibility_are_not_salvaged(self):
        for options in (
            dict(life_reference=50_000, verified_2026_under23_dependent=True),
            dict(life_reference=60_000),
        ):
            with self.subTest(options=options), self.assertRaises(ValueError):
                calculate_insurance(year=2026, record=insurance(
                    new_life=30_000, old_life=100_000,
                    no_2026_under23_life_exception_confirmed=False, **options))

    @staticmethod
    def row(life, withheld, **family):
        return {"year": 2026, "fields": {"salary_gross": 7_000_000, "salary_reference": 5_200_000,
                "basic_reference": 670_000, "social_insurance": 1_000_000,
                "deductions_reference": 1_670_000 + life, "income_tax_withheld": withheld,
                "life_new": 30_000, "life_old": 100_000, "life_deduction_reference": life,
                **family}, "warnings": [], "format": "PDF_TEXT"}

    def test_corrected_and_stale_withholding_slips_are_not_interchangeable(self):
        for family, life, withheld, ok in (
            ({"under16_count": 1}, 60_000, 272_000, True),
            ({"under16_count": 1}, 50_000, 274_100, False),
            ({"under16_count": 1, "under23_life_eligible_flag": 0}, 50_000, 274_100, False),
            ({}, 50_000, 274_100, False),
            ({"under16_count": 0}, 50_000, 274_100, False),
            ({"under16_count": 0, "under23_life_eligible_flag": 0}, 50_000, 274_100, True),
            ({"under16_count": True}, 60_000, 272_000, False),
        ):
            with self.subTest(family=family, life=life):
                e=self.row(life, withheld, **family)
                direct=evaluate_page(1,e)
                detailed=make_automatic_reference(e,2026)
                self.assertEqual(direct["STATUS"], "PROVISIONAL" if ok else "HOLD")
                self.assertEqual(detailed["status"], "AUTO_REFERENCE" if ok else "HOLD")
                if not ok:
                    self.assertEqual(direct["REFERENCE_LIMIT"], "")
                    self.assertNotIn("limit", detailed)

    def test_adult_claims_never_skip_full_deductions_in_direct_batch(self):
        for category, allowance, withheld, extra in (
            ("dependent_general_count", 380_000, 215_900, {"under23_life_eligible_flag": 1}),
            ("dependent_special_count", 630_000, 190_400, {}),
            ("dependent_elderly_count", 480_000, 205_700, {"under16_count": 1}),
            ("dependent_cohabiting_elderly_count", 580_000, 195_500, {"under16_count": 1}),
        ):
            with self.subTest(category=category):
                e=self.row(60_000, 272_000, **{category: 1, **extra})
                for valid_total in (False, True):
                    if valid_total:
                        e["fields"]["deductions_reference"] += allowance
                        e["fields"]["income_tax_withheld"] = withheld
                    direct=evaluate_page(1,e)
                    detailed=make_automatic_reference(e,2026)
                    self.assertEqual((direct["STATUS"], direct["REFERENCE_LIMIT"]), ("HOLD",""))
                    self.assertEqual(detailed["status"], "AUTO_REFERENCE" if valid_total else "HOLD")
        for field in ("dependent_general_count","dependent_special_count",
                      "dependent_elderly_count","dependent_cohabiting_elderly_count",
                      "spouse_deduction_reference","spouse_eligibility_flag"):
            for raw in (True, False, "", None, -1, 1.0):
                with self.subTest(field=field, value=raw):
                    d=evaluate_page(1,self.row(60_000,272_000,under16_count=1,**{field:raw}))
                    self.assertEqual((d["STATUS"],d["REFERENCE_LIMIT"]), ("HOLD",""))

    def test_source_free_known_under23_cannot_be_confirmed_ineligible(self):
        from research_salary_source_free import salary_case
        p={k: 0 for k in PREMIUM_KEYS};p.update(new_life=30_000,old_life=100_000)
        def case(year,flag,paid,**family):
            return salary_case(year,7_000_000,1_000_000,"standard",True,
                               premiums=paid,under23_eligible=flag,**family)
        for family in ({"under16":1},{"special":1}):
            with self.assertRaisesRegex(ValueError,"UNDER23_FAMILY_CONFIRMATION_CONFLICT"):
                case(2026,False,p,**family)
            self.assertEqual(case(2026,True,p,**family)["national_life"],60_000)
            self.assertEqual(case(2025,False,p,**family)["national_life"],50_000)
            self.assertEqual(case(2026,False,{**p,"new_life":0},**family)["national_life"],50_000)
        # A general dependent can be >=23. An independently confirmed
        # negative is compatible with ordinary relief in this case.
        self.assertEqual(case(2026,False,p,general=1)["national_life"],50_000)
