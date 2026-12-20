"""Synthetic Excel UI structure only: no calculation engine or Windows Excel."""
import ast
from pathlib import Path
import tempfile
import unittest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.hyperlink import Hyperlink

def fill(sheet):
    tree=ast.parse(Path(__file__).with_name("build_workbook.py").read_text(encoding="utf-8"))
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="build")
    funcs=[n for n in build.body if isinstance(n,ast.FunctionDef) and n.name in ("bar","note")]
    source_lines=Path(__file__).with_name("build_workbook.py").read_text(encoding="utf-8").splitlines()
    start=next(i for i,l in enumerate(source_lines) if '# A navigation-only entry' in l)
    end=next(i for i,l in enumerate(source_lines) if '# D72:D77 belong' in l)
    top_start=next(i for i,l in enumerate(source_lines) if 'home.merge_cells("A2:D2")' in l)
    top_end=next(i for i,l in enumerate(source_lines) if 'home.row_dimensions[2].height = 25' in l)
    import textwrap
    ns=dict(home=sheet,Alignment=Alignment,Font=Font,PatternFill=PatternFill,Hyperlink=Hyperlink)
    exec(compile(ast.Module(body=funcs,type_ignores=[]),"<fixed helpers>","exec"),ns)
    for part in (source_lines[top_start:top_end+1],source_lines[start:end]):
        exec(compile(textwrap.dedent("\n".join(part)),"<fixed menu>","exec"),ns)

class Menu(unittest.TestCase):
    def setUp(self):
        self.book=Workbook()
        self.sheet=self.book.active
        self.sheet.title="操作画面"
        self.sheet.print_area="A1:D39"
        self.sheet["B44"]="給与・通常"
        self.sheet["C6"]="=1+2"
        fill(self.sheet)

    def test_start_action_names_materials(self):
        self.assertIn("源泉票あり・源泉票なし",self.sheet["A2"].value)
        self.assertEqual(self.sheet["A2"].hyperlink.location,"'操作画面'!A95")
        self.assertIn("2つ利用可・2つ開発中",self.sheet["A95"].value)

    def test_missing_or_post_deduction_amount_has_no_active_target(self):
        for row in (99,103):
            self.assertIsNone(self.sheet[f"A{row}"].hyperlink)
            self.assertIn("開発中",self.sheet[f"A{row}"].value)
            self.assertIn("利用不可",self.sheet[f"A{row+1}"].value)
        self.assertIn("③の控除前所得欄には入力しない",self.sheet["A104"].value)

    def test_eligible_routes_and_manual_choice(self):
        self.assertEqual(self.sheet["A97"].hyperlink.location,"'操作画面'!A10")
        self.assertEqual(self.sheet["A101"].hyperlink.location,"'操作画面'!A42")
        self.assertIn("「申告分離」を選び",self.sheet["A102"].value)
        self.assertIn("移動のみ",self.sheet["A96"].value)
        self.assertIn("自動で変更しません",self.sheet["A96"].value)

    def test_save_reopen_preserves_data_formulas_and_print_area(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/"synthetic-menu.xlsx"
            self.book.save(p)
            wb=load_workbook(p)
            try:
                h=wb["操作画面"]
                self.assertEqual(h["B44"].value,"給与・通常")
                self.assertEqual(h["C6"].value,"=1+2")
                self.assertEqual(str(h.print_area),"'操作画面'!$A$1:$D$39")
                self.assertEqual(h["A105"].hyperlink.location,"'操作画面'!A1")
                self.assertFalse(any(c.data_type=="f" for row in h.iter_rows(min_row=95,max_row=105) for c in row))
            finally:
                wb.close()

if __name__=="__main__":
    unittest.main()
