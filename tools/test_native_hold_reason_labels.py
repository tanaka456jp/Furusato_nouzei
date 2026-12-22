"""Synthetic checks for reason-only display; no new calculation authority."""
import unittest
from pathlib import Path
from unittest.mock import patch

from bulk_salary_only import all_page_rows, native_hold_reason, NATIVE_REVIEW_REASONS

class NativeHoldReasonLabels(unittest.TestCase):
    def test_exact_allowlist_and_fallback(self):
        for warning, expected in NATIVE_REVIEW_REASONS.items():
            with self.subTest(warning=warning):
                e = {"format": "PDF_PAGE_SELECTED", "warnings": ["MULTIPAGE_SELECTED_PAGE_REVIEW", warning]}
                self.assertEqual(native_hold_reason(e), expected)
                self.assertEqual(native_hold_reason({**e, "warnings": [warning, warning]}), expected)
                self.assertEqual(native_hold_reason({**e, "format": "STRUCTURED_JSON"}), "AUTO_SOURCE_HOLD")
                self.assertEqual(native_hold_reason({**e, "warnings": [warning, {"unknown": 1}]}), "AUTO_SOURCE_HOLD")
                self.assertEqual(native_hold_reason({**e, "warnings": [warning, "UNRECOGNIZED_WARNING"]}), "PDF_MULTIPLE_SOURCE_REVIEW")
        for warnings in (None, [], "UNSUPPORTED_NATIVE_FORM_SCAN_LIMIT", ["=unsafe"], ["PRIVATE_TEXT_EXAMPLE"]):
            self.assertEqual(native_hold_reason({"format": "PDF_TEXT", "warnings": warnings}), "AUTO_SOURCE_HOLD")

    def test_multiple_categories_order_independent(self):
        one = "UNSUPPORTED_NATIVE_FORM_SCAN_LIMIT"
        two = "UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE"
        for codes in ([one, two], [two, one]):
            self.assertEqual(native_hold_reason({"format": "PDF_TEXT", "warnings": codes}), "PDF_MULTIPLE_SOURCE_REVIEW")

    def test_batch_diagnostic_preserves_every_other_cell_and_normal_page(self):
        # Real downstream reference evaluator is not mocked. Only acquisition
        # supplies synthetic observations for this bridge-focused test.
        base = {"format": "PDF_TEXT", "schema": "furusato-withholding-extract/v1",
                "status": "REQUIRES_REVIEW", "year": 2026,
                "fields": {"salary_gross": 3200000, "salary_reference": 2160000,
                 "deductions_reference": 1350000, "income_tax_withheld": 41300,
                 "social_insurance": 310000, "basic_reference": 1040000},
                "municipality_hint": {"class": "STANDARD"}}
        normal = {**base, "warnings": [], "status": "READY_FOR_EXCEL_CROSSCHECK"}
        for warning, code in NATIVE_REVIEW_REASONS.items():
            def run(diag):
                with patch("withholding_reader.pdf_page_count", return_value=2), patch("withholding_reader.extract", side_effect=[{**base, "warnings": [warning]}, normal]), patch("bulk_salary_only.native_hold_reason", side_effect=diag):
                    return all_page_rows(Path("synthetic.pdf"), target_year=2026)
            old = run(lambda _: "AUTO_SOURCE_HOLD")
            new = run(native_hold_reason)
            self.assertEqual(old[0]["STATUS"], "HOLD")
            self.assertEqual(new[0]["STATUS"], "HOLD")
            self.assertEqual(new[0]["REFERENCE_LIMIT"], "")
            self.assertEqual(new[0]["REASON"], code)
            self.assertEqual({**old[0], "REASON": code}, new[0])
            self.assertEqual(old[1], new[1])
            self.assertEqual(new[1]["STATUS"], "PROVISIONAL")

    def test_vba_static_has_display_label_for_every_emitted_enum(self):
        source = (Path(__file__).resolve().parent.parent / "vba" / "TaxLawUpdater.bas").read_text(encoding="utf-8-sig")
        for code in set(NATIVE_REVIEW_REASONS.values()) | {"PDF_MULTIPLE_SOURCE_REVIEW"}:
            self.assertIn(f'"{code}"', source)
        self.assertIn("Case Else", source)

if __name__ == "__main__":
    unittest.main()
