"""Exercise the exact workbook builder's batch correction sheet on synthetic XLSX.

This is an off-line OOXML regression; not an Excel renderer, VBA, or DPI test.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import math
import textwrap
import unittest
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.worksheet.hyperlink import Hyperlink

TOOLS = Path(__file__).resolve().parent
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def build_editor(source):
    lines = Path(source).read_text(encoding="utf-8").splitlines()
    start = next(i for i,line in enumerate(lines) if "# Batch source-detail editor." in line)
    end = next(i for i,line in enumerate(lines) if "# Prepared per-person report sheet," in line)
    book = Workbook()
    book.active.title = "一括入力修正"
    editor = book.active
    ns = dict(editor=editor, Alignment=Alignment, Font=Font, PatternFill=PatternFill,
              Protection=Protection, Hyperlink=Hyperlink)
    exec(compile(textwrap.dedent("\n".join(lines[start:end])),
                 "<fixed batch editor builder section>", "exec"), ns)
    return book


def fill_synthetic(sheet):
    # Synthetic identifiers and input values only. No original PDF, provenance
    # token, or taxpayer amount is used or reconstructed.
    for row in range(6,106):
        for col in range(1,36):
            value = {1:f"架空確認{row:03}", 2:row-5,
                     3:2025+(row%2), 4:2026, 5:"合成自治体",
                     6:"SYNTHETIC_KIND",7:f"SYNTHETIC_NOTE_{row}"}.get(col, row*100+col)
            sheet.cell(row,col,value)


class BatchEditorViewport(unittest.TestCase):
    def setUp(self):
        self.book = build_editor(TOOLS/"build_workbook.py")
        self.sheet = self.book.active
    def tearDown(self):
        self.book.close()

    def test_identity_and_recalculation_stay_in_fixed_pane(self):
        sheet = self.sheet
        pane = sheet.sheet_view.pane
        self.assertEqual(sheet.freeze_panes,"D6")
        self.assertEqual((pane.xSplit,pane.ySplit,pane.topLeftCell,pane.state),(3,5,"D6","frozen"))
        self.assertEqual(pane.activePane,"bottomRight")
        self.assertEqual([sheet.cell(5,c).value for c in range(1,6)],
            ["氏名","原票番号","原票年","試算対象年","自治体区分"])
        self.assertEqual(sheet["A4"].hyperlink.location,"'一括計算一覧'!A1")
        self.assertEqual(sheet["C4"].value,"修正値で全員再計算")
        self.assertIn("氏名・原票番号・原票年は左に固定",sheet["A2"].value)
        self.assertIn("試算対象年・自治体を確認",sheet["A2"].value)
        self.assertIn("同じ行の数字のみ修正",sheet["A2"].value)
        self.assertIn("原票番号はページ順（左右並びは左→右）",sheet["A2"].value)
        self.assertIn("所得控除合計は編集せず",sheet["A2"].value)
        setup=(TOOLS/"setup.ps1").read_text(encoding="utf-8-sig")
        self.assertIn("Add-WorkbookButton $editor 'C4' '修正値で全員再計算' 'RecalculateBatchFromEditor'",setup)
        self.assertIn("Add-WorkbookButton $editor 'H4' '個別試算' 'SimulateSelectedBatchPerson'",setup)
        self.assertIn("$area.Left + 2, $area.Top + 2, $area.Width - 4, $area.Height - 4",setup)
        # Existing C4 is completely inside the fixed first three columns.
        # H4 was already outside H6, and remains a scrollable action.
        self.assertLessEqual(sheet["C4"].column,pane.xSplit)
        self.assertGreater(sheet["H4"].column,pane.xSplit)

    def test_lock_filter_hidden_provenance_and_input_areas(self):
        sheet=self.sheet
        self.assertEqual(sheet.auto_filter.ref,"A5:AI105")
        self.assertEqual(sheet.sheet_view.zoomScale,80)
        self.assertTrue(sheet.column_dimensions["F"].hidden and sheet.column_dimensions["G"].hidden)
        self.assertTrue(all(not sheet.column_dimensions[c].hidden for c in ("A","B","C","D","E","H","AI")))
        self.assertEqual(str(sheet.merged_cells),"A1:AI1 A2:AI2 A3:AI3")
        self.assertEqual(sheet.row_dimensions[4].height,34)
        self.assertEqual(sheet.row_dimensions[5].height,44)
        for r in (6,55,105):
            for c in range(1,36):
                self.assertEqual(sheet.cell(r,c).protection.locked,c in (2,6,7))
                self.assertEqual(sheet.cell(r,c).number_format,"#,##0" if c>=8 else "General")
        self.assertFalse(any("所得控除合計" in str(sheet.cell(5,c).value) for c in range(1,36)))
        self.assertEqual(sheet.page_setup.orientation,"landscape")

    def test_real_xlsx_roundtrip_scrolled_far_right(self):
        sheet=self.sheet
        fill_synthetic(sheet)
        snapshot=tuple(tuple(sheet.cell(r,c).value for c in range(1,36)) for r in range(6,106))
        # Represent a far-right scrolled view in OOXML, without claiming Excel
        # has actually rendered or executed an edit/command.
        sheet.sheet_view.pane.topLeftCell="X6"
        selection=next(s for s in sheet.sheet_view.selection if s.pane=="bottomRight")
        selection.activeCell="AI55"
        selection.sqref="AI55"
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"synthetic-batch-editor.xlsx"
            self.book.save(dest)
            with ZipFile(dest) as z:
                xml=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
                pane=xml.find(f"{NS}sheetViews/{NS}sheetView/{NS}pane")
                self.assertEqual(pane.attrib["xSplit"],"3")
                self.assertEqual(pane.attrib["ySplit"],"5")
                self.assertEqual(pane.attrib["topLeftCell"],"X6")
                self.assertEqual(pane.attrib["state"],"frozen")
            restored=load_workbook(dest)
            try:
                view=restored.active
                self.assertEqual((view.sheet_view.pane.xSplit,view.sheet_view.pane.ySplit),(3,5))
                self.assertEqual(view.sheet_view.pane.topLeftCell,"X6")
                self.assertEqual(view["A4"].hyperlink.location,"'一括計算一覧'!A1")
                self.assertEqual(view["C4"].value,"修正値で全員再計算")
                self.assertEqual(view.auto_filter.ref,"A5:AI105")
                self.assertEqual(snapshot,tuple(tuple(view.cell(r,c).value for c in range(1,36)) for r in range(6,106)))
                self.assertTrue(view["B55"].protection.locked and view["F55"].protection.locked and view["G55"].protection.locked)
            finally:
                restored.close()

    def test_width_budget_model_preserves_recalculation(self):
        # Excel-like nominal 96 DPI width approximation, independent of any
        # actual monitor/installed font. Compare the same sheet and scaling.
        widths=[self.sheet.column_dimensions[chr(64+i)].width for i in range(1,6)]
        px=lambda width: math.floor(width*7+5)
        old_fixed=sum(px(w) for w in widths[:5])
        new_fixed=sum(px(w) for w in widths[:3])
        self.assertGreater(old_fixed-new_fixed,200)
        for scale in (1.0,1.25,1.5,2.0):
            old=old_fixed*.8*scale
            new=new_fixed*.8*scale
            self.assertGreater(old-new,160*scale)
            # Width available to table after left frozen band grows. No
            # statement about rendered text width, exact viewport or DPI.
            self.assertLess(new,old)


if __name__=="__main__":
    unittest.main(verbosity=2)
