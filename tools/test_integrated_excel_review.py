"""Structural regression for the opt-in integrated review (not an Excel run)."""
import tempfile
import unittest
from pathlib import Path
from openpyxl import load_workbook
from build_workbook import ROOT, build
from integrated_excel_review import BASE_TITLE, MARKER, RESEARCH_SHEETS, add_research_review

class IntegrationTest(unittest.TestCase):
    def test_review_is_opt_in_and_preserves_all_legacy_cells_and_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            source = ROOT / "workbook/baseline.xlsx"
            ordinary, review = Path(tmp) / "ordinary.xlsx", Path(tmp) / "review.xlsx"
            build(source, ordinary)
            build(source, review, integration_review=True)
            a, b = load_workbook(ordinary), load_workbook(review)
            try:
                self.assertEqual(a.active.title, "操作画面")
                self.assertEqual(b.active.title, "操作画面")
                self.assertEqual(a["操作画面"]["A1"].value, BASE_TITLE)
                self.assertEqual(b["操作画面"]["A1"].value, BASE_TITLE + " " + MARKER)
                self.assertEqual(b.sheetnames, a.sheetnames + list(RESEARCH_SHEETS))
                self.assertFalse(b._external_links)
                self.assertEqual(a.calculation, b.calculation)
                for left in a:
                    right = b[left.title]
                    self.assertEqual(left.sheet_state, right.sheet_state, left.title)
                    self.assertEqual(str(left.merged_cells), str(right.merged_cells), left.title)
                    self.assertEqual(left.print_area, right.print_area, left.title)
                    self.assertEqual(left.freeze_panes, right.freeze_panes, left.title)
                    self.assertEqual(left.data_validations, right.data_validations, left.title)
                    self.assertEqual(left.protection, right.protection, left.title)
                    for row in left:
                        for cell in row:
                            other = right[cell.coordinate]
                            if left.title != "操作画面" or cell.coordinate != "A1":
                                self.assertEqual(cell.value, other.value, f"{left.title}!{cell.coordinate}")
                            self.assertEqual(cell._style, other._style, f"{left.title}!{cell.coordinate}")
                            self.assertEqual(cell.hyperlink, other.hyperlink, f"{left.title}!{cell.coordinate}")
                            if cell.data_type == "f":
                                self.assertFalse(any(name in cell.value for name in RESEARCH_SHEETS))
                direct, grid, salary, housing = [b[name] for name in RESEARCH_SHEETS]
                self.assertEqual(direct["B23"].value, "未提供（研究専用）")
                self.assertEqual(salary["B20"].value, "未提供（研究専用）")
                self.assertTrue(all(sheet.protection.sheet for sheet in (direct,grid,salary,housing)))
                self.assertEqual(grid.sheet_state, "hidden")
                self.assertEqual(grid.max_row, 60001)
                self.assertIn("研究探索明細", direct["B55"].value)
                self.assertIn("給与年収・研究", housing["B8"].value)
                for sheet, coords in ((direct,("B9","B10","B14")),(salary,("B5","B6")),(housing,("B4","B5"))):
                    for coord in coords:
                        self.assertIsNone(sheet[coord].value)
                        self.assertFalse(sheet[coord].protection.locked)
                with self.assertRaisesRegex(ValueError, "COLLISION"):
                    add_research_review(b)
            finally:
                a.close()
                b.close()

if __name__ == "__main__":
    unittest.main(verbosity=2)
