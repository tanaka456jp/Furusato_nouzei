"""Synthetic source-year G46 checks; no PDF, Excel, or taxpayer records."""
import unittest

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import evaluate_page


REVIEW = "MORTGAGE_BASIC_DEDUCTION_REVIEW"  # existing localized bridge code


def evidence(year, gross, income, basic, social, source_tax):
    return {"year": year, "format": "STRUCTURED_TEXT", "warnings": [],
            "fields": {"salary_gross": gross, "salary_reference": income,
                       "basic_reference": basic, "deductions_reference": social + basic,
                       "social_insurance": social, "income_tax_withheld": source_tax,
                       "under16_count": 0}}


def withholding(income, deductions):
    # Independent ordinary year-end example oracle: rate/offset table,
    # not production's marginal-slice model. Limited to these cases.
    taxable = max(0, income - deductions) // 1000 * 1000
    for ceiling, percent, offset in [(1950000, 5, 0), (3300000, 10, 97500),
                                    (6950000, 20, 427500), (9000000, 23, 636000)]:
        if taxable <= ceiling:
            tax = taxable * percent // 100 - offset
            return tax * 1021 // 100000 * 100
    raise ValueError("test outside oracle")


class BasicReferenceTests(unittest.TestCase):
    def test_conflicting_original_never_changes_local_reference_to_another_number(self):
        for gross, income, social, withheld, correct in (
                (6500000, 4760000, 900000, 188300, 87000),
                (1740000, 1000000, 100000, 0, 11000)):
            for raw in (1040000, 670000, 0, -1, None, True, "1040000", 1040000.0):
                with self.subTest(gross=gross, raw=raw):
                    e = evidence(2026, gross, income, 1040000, social, withheld)
                    e["fields"]["basic_reference"] = raw
                    actual = make_automatic_reference(e, 2026)
                    direct = evaluate_page(1, e)
                    if type(raw) is int and raw == 1040000:
                        self.assertEqual((actual["status"], actual["limit"]), ("AUTO_REFERENCE", correct))
                        self.assertEqual((direct["STATUS"], direct["REFERENCE_LIMIT"]), ("PROVISIONAL", correct))
                        self.assertEqual(actual["report_trace"]["R_RESIDENT_DEDUCTIONS"], social + 430000)
                    else:
                        self.assertEqual(actual, {"status": "HOLD", "reason": REVIEW})
                        self.assertEqual((direct["STATUS"], direct["REFERENCE_LIMIT"]), ("HOLD", ""))

    def test_absence_only_allows_a_labelled_hypothesis_not_a_source_observation(self):
        e = evidence(2026, 1740000, 1000000, 1040000, 100000, 0)
        del e["fields"]["basic_reference"]
        actual = make_automatic_reference(e, 2026)
        self.assertEqual((actual["status"], actual["limit"]), ("AUTO_REFERENCE", 11000))
        self.assertIn("SOURCE_BASIC_ASSUMED_NOT_READ", actual["reason"])
        self.assertEqual(evaluate_page(1, e)["STATUS"], "HOLD")
        e["fields"]["income_tax_withheld"] = 100
        self.assertEqual(make_automatic_reference(e, 2026)["reason"], "SOURCE_TAX_NOT_RECONCILED")

    def test_text_and_pdf_missing_observation_never_mean_a_blank_or_default(self):
        e = evidence(2026, 1740000, 1000000, 1040000, 100000, 0)
        for fmt in ("PDF_TEXT", "PDF_PAGE_SELECTED", "TEXT_LABELS"):
            e["format"] = fmt
            e["fields"]["basic_reference"] = 1040000
            self.assertEqual(make_automatic_reference(e, 2026)["limit"], 11000)
            del e["fields"]["basic_reference"]
            self.assertEqual(make_automatic_reference(e, 2026), {"status": "HOLD", "reason": REVIEW})
        # Actual fixed label reader can omit even an expressly printed zero.
        # If a later reader learns the label, both paths must still HOLD.
        from withholding_reader import extract_labelled, finish
        labelled = ("支払金額：1740000\n給与所得控除後の金額：1000000\n"
                    "所得控除の額の合計額：1140000\n源泉徴収税額：0\n"
                    "社会保険料等の金額：100000\n基礎控除の額：0")
        fields, flags = extract_labelled(labelled, with_flags=True)
        self.assertEqual(make_automatic_reference(finish(2026, fields, "TEXT_LABELS", flags), 2026),
                         {"status": "HOLD", "reason": REVIEW})

    def test_r7_slip_is_not_checked_against_r8_donation_year_or_gross_wages(self):
        # Identical G05 is in the 680k (R7) and 1040k (R8) bands; gross is not G05.
        for year, expected, wrong in ((2025, 680000, 1040000), (2026, 1040000, 680000)):
            e = evidence(year, 6500000, 4760000, expected, 900000,
                         withholding(4760000, expected + 900000))
            for target in range(year, 2027):
                with self.subTest(year=year, target=target):
                    e["fields"]["basic_reference"] = expected
                    self.assertEqual(make_automatic_reference(e, target)["report_trace"]["R_SOURCE_BASIC"], expected)
                    e["fields"]["basic_reference"] = wrong
                    self.assertEqual(make_automatic_reference(e, target), {"status": "HOLD", "reason": REVIEW})
        self.assertEqual(make_automatic_reference(e, 2027)["reason"], "TARGET_YEAR_UNAPPROVED")

    def test_blank_g26_low_income_path_keeps_exemption_but_must_accept_source_g46(self):
        e = evidence(2026, 840000, 100000, 1040000, 0, 0)
        e["warnings"].append("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW")
        direct = evaluate_page(1, e)
        self.assertEqual((direct["STATUS"], direct["REFERENCE_LIMIT"]), ("PROVISIONAL", 0))
        for value in (670000, 0, 1040001):
            e["fields"]["basic_reference"] = value
            direct = evaluate_page(1, e)
            self.assertEqual((direct["STATUS"], direct["REFERENCE_LIMIT"], direct["REASON"]), ("HOLD", "", REVIEW))
            self.assertEqual(make_automatic_reference(e, 2026), {"status": "HOLD", "reason": REVIEW})

    def test_source_year_inclusive_tax_band_boundaries(self):
        # NTA No.1199: source-year total income (ordinary resident, salary only).
        for inc, expected in ((4889999, 1040000), (4890000, 1040000), (4890001, 670000),
                              (6549999, 670000), (6550000, 670000), (6550001, 620000)):
            # All these wages are within the 6.6m..8.5m formula or the adjacent
            # capped salary deduction for 6.55m (the 8.5m/6.55m seam).
            gross = ((inc+1100000)*10+8)//9 if inc <= 6550000 else inc + 1950000
            # For the adjacent (floor) formula, use exact national calculation.
            for delta in (0, 1, -1):
                e = evidence(2026, gross, inc, expected, 500000, withholding(inc, expected+500000))
                e["fields"]["basic_reference"] += delta
                actual = make_automatic_reference(e, 2026)
                with self.subTest(income=inc, delta=delta):
                    if delta:
                        self.assertEqual(actual, {"status": "HOLD", "reason": REVIEW})
                    else:
                        self.assertEqual(actual["status"], "AUTO_REFERENCE")
                        self.assertEqual(actual["report_trace"]["R_SOURCE_BASIC"], expected)


if __name__ == "__main__":
    import unittest

    unittest.main()
