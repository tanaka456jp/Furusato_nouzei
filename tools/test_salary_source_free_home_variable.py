"""Static regression for the salary source-free Excel acceptance script."""
from pathlib import Path
import re
import unittest

SOURCE = Path(__file__).with_name("test_salary_source_free_excel.ps1")


class SourceFreeWorksheetHandleTests(unittest.TestCase):
    def setUp(self):
        self.text = SOURCE.read_text(encoding="utf-8-sig")

    def test_does_not_assign_read_only_home(self):
        self.assertIsNone(re.search(r"(?im)^\s*\$home\s*=", self.text))

    def test_keeps_key_input_and_limit_checks(self):
        for cell in ("B8", "B12"):
            self.assertIn(f"$operationSheet.Range('{cell}')", self.text)
        self.assertIn("SALARY_RESEARCH_LEAKED_INTO_STANDARD_INPUT_OR_LIMIT", self.text)

    def test_releases_the_same_worksheet(self):
        self.assertIn("$operationSheet=$book.Worksheets.Item('操作画面')", self.text)
        self.assertIn("FinalReleaseComObject($operationSheet)", self.text)

if __name__ == "__main__":
    unittest.main(verbosity=2)
