"""Static regression for the Windows-only Excel research acceptance scripts."""
from pathlib import Path
import re
import unittest

TOOLS = Path(__file__).resolve().parent
CASES = {
    "test_salary_source_free_excel.ps1": "SALARY_RESEARCH_LEAKED_INTO_STANDARD_INPUT_OR_LIMIT",
    "test_direct_taxable_excel_research.ps1": "DIRECT_RESEARCH_LEAKED_INTO_STANDARD_INPUT_OR_LIMIT",
}


class SourceFreeWorksheetHandleTests(unittest.TestCase):
    def test_no_home_assignment(self):
        for script in CASES:
            with self.subTest(script=script):
                text = (TOOLS / script).read_text(encoding="utf-8-sig")
                self.assertIsNone(re.search(r"(?im)^\s*\$home\s*=", text))

    def test_keeps_key_input_and_limit_checks(self):
        for script, marker in CASES.items():
            with self.subTest(script=script):
                text = (TOOLS / script).read_text(encoding="utf-8-sig")
                for cell in ("B8", "B12"):
                    self.assertIn(f"$operationSheet.Range('{cell}')", text)
                self.assertIn(marker, text)

    def test_releases_the_same_worksheet(self):
        for script in CASES:
            with self.subTest(script=script):
                text = (TOOLS / script).read_text(encoding="utf-8-sig")
                self.assertIn("$operationSheet=$book.Worksheets.Item('操作画面')", text)
                self.assertIn("FinalReleaseComObject($operationSheet)", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
