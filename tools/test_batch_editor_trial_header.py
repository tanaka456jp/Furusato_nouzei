"""Offline display regression for the batch edit trial-donation column.

Use the actual editor construction block without loading a taxpayer workbook
or running VBA. The saved XLSX is synthetic; native Excel display is separate.
Run: python tools/test_batch_editor_trial_header.py
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import textwrap
import unittest

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.worksheet.hyperlink import Hyperlink
from openpyxl.utils import get_column_letter


CAPTION = "申告時の試算寄附額（任意・千円単位、空欄はワンストップ参考額）"


def construct_editor(source_path):
    source = Path(source_path).read_text(encoding="utf-8")
    begin = "    # Batch source-detail editor."
    end = "    # Prepared per-person report sheet,"
    if source.count(begin) != 1 or source.count(end) != 1:
        raise ValueError("EDITOR_BLOCK_BOUNDARY_UNEXPECTED")
    block = textwrap.dedent(source[source.index(begin):source.index(end)])
    book = Workbook()
    book.active.title = "一括計算一覧"
    editor = book.create_sheet("一括入力修正")
    namespace = dict(editor=editor, Alignment=Alignment, Font=Font,
                     PatternFill=PatternFill, Protection=Protection,
                     Hyperlink=Hyperlink)
    exec(compile(block, str(source_path), "exec"), namespace)
    return book, editor


class TrialDonationHeaderTest(unittest.TestCase):
    def setUp(self):
        self.book, self.editor = construct_editor(
            Path(__file__).with_name("build_workbook.py"))

    def tearDown(self):
        self.book.close()

    def test_header_and_other_column_widths(self):
        sheet = self.editor
        self.assertEqual(sheet["AI5"].value, CAPTION)
        self.assertTrue(sheet["AI5"].alignment.wrap_text)
        self.assertEqual(sheet["AI5"].font.sz, 9)
        self.assertTrue(sheet["AI5"].font.bold)
        self.assertEqual(sheet.row_dimensions[5].height, 44)
        self.assertEqual(sheet.column_dimensions["AI"].width, 40)
        for idx in range(1, 35):
            self.assertEqual(sheet.column_dimensions[get_column_letter(idx)].width,
                             25 if idx == 1 else 14 if idx in (2, 3, 4) else 18)

    def test_synthetic_xlsx_roundtrip_keeps_identity_and_input_rules(self):
        sheet = self.editor
        trial = [None, 2000, 17000, 1_000_000_000]
        for row in range(6, 106):
            sheet[f"A{row}"] = "架空表示専用"
            sheet[f"B{row}"] = row - 5
            sheet[f"C{row}"] = 2026
            sheet[f"AI{row}"] = trial[(row - 6) % len(trial)]
        self.book.active["A1"] = "合成表示検証"
        self.book.active["B1"] = "='一括入力修正'!AI7"
        with TemporaryDirectory() as folder:
            file = Path(folder) / "synthetic.xlsx"
            self.book.save(file)
            read = load_workbook(file, data_only=False)
            try:
                reopened = read["一括入力修正"]
                self.assertEqual(reopened["AI5"].value, CAPTION)
                self.assertEqual(reopened.column_dimensions["AI"].width, 40)
                self.assertEqual(reopened.freeze_panes, "D6")
                self.assertEqual(reopened.auto_filter.ref, "A5:AI105")
                self.assertTrue(reopened.column_dimensions["F"].hidden)
                self.assertTrue(reopened.column_dimensions["G"].hidden)
                self.assertEqual(set(map(str, reopened.merged_cells.ranges)),
                                 {"A1:AI1", "A2:AI2", "A3:AI3"})
                self.assertEqual(reopened["C4"].value, "修正値で全員再計算")
                self.assertEqual(reopened["A4"].hyperlink.location, "'一括計算一覧'!A1")
                self.assertEqual(read["一括計算一覧"]["B1"].value, "='一括入力修正'!AI7")
                for row in range(6, 106):
                    self.assertEqual(reopened.row_dimensions[row].height, 22)
                    self.assertEqual(reopened[f"B{row}"].value, row - 5)
                    self.assertEqual(reopened[f"AI{row}"].value, trial[(row - 6) % len(trial)])
                    self.assertEqual(reopened[f"AI{row}"].number_format, "#,##0")
                    for idx in range(1, 36):
                        self.assertEqual(reopened.cell(row, idx).protection.locked,
                                         idx in (2, 6, 7))
            finally:
                read.close()


if __name__ == "__main__":
    unittest.main()
