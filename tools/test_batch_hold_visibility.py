"""Synthetic batch overview OOXML only; no Excel/VBA/tax acceptance."""
from pathlib import Path
import ast
import tempfile
import unittest
from zipfile import ZipFile
from xml.etree import ElementTree as ET
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.hyperlink import Hyperlink

NS={"s":"http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
HOLD="HOLD／要確認"
LEGEND='=IF(IFERROR(SUMPRODUCT(--ISNUMBER($B$6:$B$105),--IFERROR((($B$6:$B$105<1)+($B$6:$B$105>D4)+($B$6:$B$105<>INT($B$6:$B$105))+(COUNTIF($B$6:$B$105,$B$6:$B$105)>1))>0,TRUE))>0,TRUE),"原票番号要確認（B列）",IF(IFERROR(OR(D4<>F4+H4,COUNTA($B$6:$B$105)<>D4,SUMPRODUCT(1- --ISNUMBER($B$6:$B$105),--IFERROR((($A$6:$A$105<>"")+($C$6:$C$105<>"")+($D$6:$D$105<>"")+($E$6:$E$105<>"")+($F$6:$F$105<>"")+($G$6:$G$105<>"")+($H$6:$H$105<>"")+($I$6:$I$105<>"")+($J$6:$J$105<>"")+($K$6:$K$105<>"")+($L$6:$L$105<>"")+($M$6:$M$105<>"")+($N$6:$N$105<>"")+($O$6:$O$105<>"")+($P$6:$P$105<>"")+($Q$6:$Q$105<>"")+($R$6:$R$105<>"")+($S$6:$S$105<>"")+($T$6:$T$105<>"")+($U$6:$U$105<>"")+($V$6:$V$105<>"")+($X$6:$X$105<>""))>0,TRUE))>0),TRUE),"HOLD・未確認あり（J/K確認）","HOLD（橙色・J/K確認）"))'
RULE='IFERROR(EXACT($J6,"HOLD／要確認"),FALSE)'

def build_slice(source, path):
    # Exact existing builder statements, isolated from tax formulas and source
    # workbook. The synthetic sheet is physically saved/reopened in tests.
    tree=ast.parse(Path(source).read_text(encoding="utf-8"))
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="build")
    lines=Path(source).read_text(encoding="utf-8").splitlines()
    start=next(i+1 for i,x in enumerate(lines) if "# Read-only multi-page overview:" in x)
    end=next(i+1 for i,x in enumerate(lines) if "# Batch source-detail editor." in x)
    nodes=[n for n in build.body if start<n.lineno<end]
    book=Workbook();sheet=book.active;sheet.title="一括計算一覧"
    book.create_sheet("操作画面");book.create_sheet("一括入力修正")
    namespace=dict(batch=sheet,Alignment=Alignment,Font=Font,PatternFill=PatternFill,
                   Protection=Protection,FormulaRule=FormulaRule,Hyperlink=Hyperlink)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),"exec"),namespace)
    # Simulate extracted row values after the existing builder, not VBA's
    # calculations; canonical HOLD and non-HOLD controls use synthetic data.
    states=[HOLD,"参考額（仮）",None,"HOLD/要確認","HOLD／要確認 ", "不明",HOLD,"参考額（仮）",None,""]
    for row in range(6,106):
        state=states[(row-6)%len(states)]
        sheet.cell(row,1,f"架空 {row:03d}")
        sheet.cell(row,2,row-5)
        sheet.cell(row,3,2026)
        sheet.cell(row,4,100000+row)
        sheet.cell(row,10,state)
        sheet.cell(row,11,f"合成理由 {row:03d}")
    # First and last rows ensure relative formula coverage at both ends.
    sheet["J105"]=HOLD
    sheet.protection.sheet=True
    book.save(path);book.close()

class HoldVisibility(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix="furusato-hold-visibility-")
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"synthetic.xlsx"
        build_slice(Path(__file__).with_name("build_workbook.py"),self.path)
        self.book=load_workbook(self.path)
        self.addCleanup(self.book.close)
        self.sheet=self.book["一括計算一覧"]

    def test_frozen_identity_and_reason_rules(self):
        s=self.sheet
        self.assertEqual(s.freeze_panes,"C6")
        self.assertEqual(s["A5"].value,"氏名")
        self.assertEqual(s["G4"].value,LEGEND)
        self.assertTrue(s["G4"].alignment.wrap_text)
        self.assertTrue(s["A5"].alignment.wrap_text)
        rules={str(key.sqref):s.conditional_formatting[key] for key in s.conditional_formatting}
        self.assertEqual(set(rules),{"A6:B105","J6:K105","H4"})
        for area in ("A6:B105","J6:K105"):
            rule=rules[area][0]
            self.assertEqual(rule.type,"expression")
            self.assertEqual(rule.formula,[RULE])
            self.assertFalse(rule.stopIfTrue)
            self.assertTrue(rule.dxf.font.bold)
            self.assertTrue(rule.dxf.font.color.rgb.endswith("9C4100"))
            self.assertTrue(rule.dxf.fill.fgColor.rgb.endswith("FFF0C2"))
        self.assertEqual(rules["H4"][0].formula,["IFERROR($H$4>0,FALSE)"])

    def test_exact_relative_scope_model_and_locked_data(self):
        s=self.sheet
        # Formula source above is asserted separately. This is an explicit
        # string equality model, NOT a calculation of Excel CF rendering.
        self.assertEqual(s["J6"].value,HOLD)
        self.assertEqual(s["J105"].value,HOLD)
        selected={r for r in range(6,106) if s.cell(r,10).value==HOLD}
        self.assertEqual(len(selected),21)
        self.assertIn(6,selected);self.assertIn(105,selected)
        self.assertNotIn(7,selected);self.assertNotIn(8,selected);self.assertNotIn(9,selected);self.assertNotIn(10,selected)
        for row in range(6,106):
            self.assertEqual(s.cell(row,1).value,f"架空 {row:03d}")
            self.assertEqual(s.cell(row,2).value,row-5)
            self.assertEqual(s.cell(row,11).value,f"合成理由 {row:03d}")
            self.assertTrue(s.cell(row,1).protection.locked)
            self.assertTrue(s.cell(row,10).protection.locked)
            self.assertTrue(s.cell(row,11).protection.locked)
            self.assertEqual(s[f"W{row}"].value,f'=IF(ISNUMBER(V{row}),MAX(0,V{row}-2000),"")')
        self.assertTrue(s.protection.sheet)
        self.assertEqual(s["H4"].value,'=SUMPRODUCT(--ISNUMBER($B$6:$B$105),--IFERROR(EXACT($J$6:$J$105,"HOLD／要確認"),FALSE))')
        self.assertEqual(s["D4"].value,'=COUNT(B6:B105)')
        self.assertEqual(s["F4"].value,'=SUMPRODUCT(--ISNUMBER($B$6:$B$105),--IFERROR(EXACT($J$6:$J$105,"参考額（仮）"),FALSE))')
        self.assertIn(s.auto_filter.ref,("A5:W105","A5:X105"))
        self.assertTrue(s.column_dimensions["L"].hidden)
        self.assertTrue(s.column_dimensions["S"].hidden)

    def test_raw_ooxml_and_base_visual_contract(self):
        s=self.sheet
        with ZipFile(self.path) as z:
            xml=ET.fromstring(z.read("xl/worksheets/sheet1.xml"))
            raw={n.attrib["sqref"]:n for n in xml.findall("s:conditionalFormatting",NS)}
            self.assertEqual(set(raw),{"A6:B105","J6:K105","H4"})
            for area in ("A6:B105","J6:K105"):
                self.assertEqual(raw[area].find("s:cfRule/s:formula",NS).text,RULE)
            style=ET.fromstring(z.read("xl/styles.xml"))
            dxfs=style.find("s:dxfs",NS)
            for n in raw.values():
                dxf=dxfs[int(n.find("s:cfRule",NS).attrib["dxfId"])]
                self.assertTrue(dxf.find("s:font/s:color",NS).attrib["rgb"].endswith("9C4100"))
                self.assertTrue(dxf.find("s:fill/s:patternFill/s:fgColor",NS).attrib["rgb"].endswith("FFF0C2"))
            self.assertEqual(xml.find("s:sheetViews/s:sheetView/s:pane",NS).attrib["xSplit"],"2")
            self.assertEqual(xml.find("s:sheetViews/s:sheetView/s:pane",NS).attrib["topLeftCell"],"C6")
        self.assertEqual(s["A4"].hyperlink.location,"'操作画面'!A1")
        self.assertEqual(s["I4"].hyperlink.location,"'一括入力修正'!A1")
        self.assertEqual(s.print_title_rows,"$1:$5")
        self.assertEqual(s.page_setup.orientation,"landscape")
        self.assertEqual(s.column_dimensions["K"].width,50)
        self.assertEqual(s.row_dimensions[5].height,34)

if __name__=="__main__":
    unittest.main()
