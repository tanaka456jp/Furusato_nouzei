import unittest
from research_r8_personal_relief import personal_relief
def read(total, n, r, year=2026):
    return personal_relief(income_year=year,resident_year=2027,national_total_income=total,resident_total_income=total,
                           national_category=n,resident_category=r,exemption_date_category=r)
class PersonalRelief(unittest.TestCase):
    def test_amounts(self):
        for k,a,b in (("widow",270000,260000),("single_parent",350000,300000)):
            z=read(5_000_000,k,k)
            self.assertEqual((z["national_deduction"],z["resident_deduction"]),(a,b))
    def test_special_limit_only(self):
        for k in ("widow","single_parent"):
            self.assertTrue(read(1_350_000,k,k)["special_resident_exemption"])
            z=read(1_350_001,k,k)
            self.assertFalse(z["special_resident_exemption"])
            self.assertEqual(z["ordinary_levy_and_donation_limit"],"NOT_EVALUATED")
    def test_unknown_is_not_zero_or_false(self):
        z=read(1_000_000,"single_parent",None)
        self.assertIsNone(z["resident_deduction"])
        self.assertIsNone(z["special_resident_exemption"])
    def test_inconsistent_status_and_unapproved_year(self):
        for x in (lambda:read(5_000_001,"widow","widow"),
                  lambda:read(1_000_000,"widow","widow",2027)):
            with self.assertRaises(ValueError): x()

    def test_distinct_assessment_date_and_tax_income(self):
        z=personal_relief(income_year=2026,resident_year=2027,
                          national_total_income=1_200_000,resident_total_income=1_250_000,
                          national_category="widow",resident_category="widow",exemption_date_category="none")
        self.assertEqual(z["resident_deduction"],260_000)
        self.assertFalse(z["special_resident_exemption"])
        z=personal_relief(income_year=2026,resident_year=2027,
                          national_total_income=1_200_000,resident_total_income=1_250_000,
                          national_category="widow",resident_category="widow",exemption_date_category=None)
        self.assertEqual(z["resident_deduction"],260_000)
        self.assertIsNone(z["special_resident_exemption"])

    def test_malformed_category_rejected_consistently(self):
        for bad in ([], {}, False, 1, "other"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                read(1_000_000,bad,"none")
    def test_exemption_category_must_be_eligible(self):
        with self.assertRaisesRegex(ValueError,"PERSONAL_EXEMPTION_CATEGORY_CONTRADICTS_INCOME"):
            personal_relief(income_year=2026,resident_year=2027,
                            national_total_income=5_100_000,resident_total_income=5_100_000,
                            national_category="none",resident_category="none",exemption_date_category="widow")
