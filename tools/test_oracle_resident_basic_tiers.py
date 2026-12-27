"""Kyoto income-deduction table (R8+ municipal years), synthetic only."""
import unittest

from audit_salary_donation_limit import verified_family_deductions


class ResidentBasicTierTests(unittest.TestCase):
    def test_resident_and_national_are_separate_at_each_inclusive_boundary(self):
        # National table: NTA No.1199. Local: Kyoto City, income deductions.
        for year in (2025, 2026):
            for income, local, national in (
                    (23_499_999, 430_000, 580_000 if year == 2025 else 620_000),
                    (23_500_000, 430_000, 580_000 if year == 2025 else 620_000),
                    (23_500_001, 430_000, 480_000),
                    (23_999_999, 430_000, 480_000),
                    (24_000_000, 430_000, 480_000),
                    (24_000_001, 290_000, 320_000),
                    (24_499_999, 290_000, 320_000),
                    (24_500_000, 290_000, 320_000),
                    (24_500_001, 150_000, 160_000),
                    (24_999_999, 150_000, 160_000),
                    (25_000_000, 150_000, 160_000)):
                with self.subTest(year=year, salary=income):
                    v = verified_family_deductions(year=year, salary_income=income,
                                                   social_insurance=123_456, general=1)
                    self.assertEqual(v["resident_deductions"], 123_456 + local + 330_000)
                    self.assertEqual(v["national_deductions"], 123_456 + national + 380_000)
                    self.assertEqual(v["national_basic"], national)
                    self.assertEqual(v["scope"], "SYNTHETIC_ONLY")

    def test_no_new_high_income_or_r9_source_year_acceptance(self):
        for params, reason in (
            (dict(year=2026, salary_income=25_000_001), "HIGH_INCOME_SPECIAL_CASE"),
            (dict(year=2026, salary_income=24_000_001, spouse="ordinary"), "SPOUSE_INCOME_LIMIT"),
            (dict(year=2027, salary_income=24_000_001), "UNAPPROVED_YEAR")):
            with self.assertRaisesRegex(ValueError, reason):
                verified_family_deductions(social_insurance=0, **params)


if __name__ == "__main__":
    unittest.main(verbosity=2)
