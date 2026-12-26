"""The actual Python batch CLI preserves mixed taxpayers and review reasons.
Windows evaluates the real consumer in verify_excel.ps1; this is not that test.
"""
import csv
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import test_native_g26_included as fixtures
from bulk_salary_only import EDIT_COLUMNS, REPORT_COLUMNS


class FieldNumberHoldBridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fixture = fixtures.NativeG26Included()
        cls.fixture.setUpClass()

    def mixed_case(self, spread, affected):
        reader = Path(__file__).with_name("withholding_reader.py")
        f = self.fixture
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            pdf, tsv = tmp / "synthetic.pdf", tmp / "synthetic.tsv"
            with f.fitz.open() as doc:
                if spread:
                    page = doc.new_page(width=841.89, height=595.28)
                for i in range(2):
                    shift = 418.1 * i if spread else 0
                    if not spread:
                        page = doc.new_page(width=595.28, height=841.89)
                    f._grid(page, shift=shift, lower="310000", spread=spread)
                    if i == affected:
                        f._upper(page, shift=shift, spread=spread)
                doc.save(pdf, garbage=4, deflate=True)
            r = subprocess.run([sys.executable, "-B", str(reader), "--input", str(pdf),
                                "--output", str(tsv), "--batch-bridge", "--batch-target-year", "2026"],
                               check=False, capture_output=True, timeout=45)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, b"BATCH_ROWS_READY"))
            with tsv.open(encoding="ascii", newline="") as stream:
                table = csv.DictReader(stream, delimiter="\t", strict=True)
                self.assertEqual(len(table.fieldnames), 55)
                self.assertEqual(len(EDIT_COLUMNS), 33)
                return list(table)

    def test_mixed_pdf_cli(self):
        # The two-up form carries both exact social-insurance and deduction
        # warnings; display both rather than conflating them with unknown errors.
        # Status, blank monetary fields and unaffected sibling assertions remain.
        for spread, expected_reason in ((False, "PDF_G26_INCLUDED_REVIEW"),
                                        (True, "PDF_SOCIAL_AND_DEDUCTIONS_REVIEW")):
            normal = self.mixed_case(spread, None)
            for affected in (0, 1):
                with self.subTest(spread=spread, affected=affected):
                    rows = self.mixed_case(spread, affected)
                    self.assertEqual([r["PAGE"] for r in rows], ["1", "2"])
                    self.assertEqual((rows[affected]["STATUS"], rows[affected]["REASON"]),
                                     ("HOLD", expected_reason))
                    for col in ("REFERENCE_LIMIT", "FILING_LIMIT", *REPORT_COLUMNS):
                        self.assertEqual(rows[affected][col], "")
                    other = 1 - affected
                    self.assertEqual(rows[other]["STATUS"], "PROVISIONAL")
                    self.assertEqual(rows[other], normal[other])
                    self.assertGreater(int(rows[other]["REFERENCE_LIMIT"]), 0)

if __name__ == "__main__":
    unittest.main()
