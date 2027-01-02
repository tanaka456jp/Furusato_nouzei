"""Synthetic workbook summary status test. Native Excel is not executed."""
from pathlib import Path
import ast
import json
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.hyperlink import Hyperlink
import sys
import unittest
import tempfile

CASES={
 "normal_26":[("A",1,2026,2026),("B",2,2026,2026)],
 "normal_25":[("A",1,2025,2025),("B",2,2025,2025)],
 "mixed":[("A",1,2025,2026),("B",2,2026,2026)],
 "missing_source":[("A",1,None,2026),("B",2,2026,2026)],
 "missing_target":[("A",1,2026,None),("B",2,2026,2026)],
 "unsupported":[("A",1,2027,2026),("B",2,2026,2025)],
 "text_year":[("A",1,"2026",2026),("B",2,2026,2026)],
 "orphan_hidden":[("A",1,None,2026),(None,None,2026,None)],
 "unknown_id":[("A",1,2026,2026),("B","2",2026,2026)],
 "missing_id":[("A",1,2026,2026),("B",None,2026,2026)],
 "empty":[],
}
def formula(src):
    lines=Path(src).read_text().splitlines()
    tree=ast.parse("\n".join(lines))
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="build")
    start=next(i+1 for i,x in enumerate(lines) if "# Read-only multi-page overview:" in x)
    end=next(i+1 for i,x in enumerate(lines) if "# Batch source-detail editor." in x)
    nodes=[n for n in build.body if start<n.lineno<end]
    book=Workbook();sheet=book.active
    ns=dict(batch=sheet,Alignment=Alignment,Font=Font,PatternFill=PatternFill,
            Protection=Protection,FormulaRule=FormulaRule,Hyperlink=Hyperlink)
    exec(compile(ast.Module(body=nodes,type_ignores=[]),str(src),"exec"),ns)
    return sheet["A3"].value

def make(src, target):
    f=formula(src);book=Workbook();book.remove(book.active)
    for case,rows in CASES.items():
        s=book.create_sheet(case);s["A3"]=f
        for r,(name,idx,origin,year) in enumerate(rows,6):
            for c,val in ((1,name),(2,idx),(12,origin),(3,year)):
                if val is not None: s.cell(r,c,val)
    book.save(target)

def audit(src):
    book=load_workbook(src,data_only=True)
    return {x.title:x["A3"].value for x in book}

EXPECTED = {
    "normal_26": ("2026年（令和8年）","2026年（令和8年）"),
    "normal_25": ("2025年（令和7年）","2025年（令和7年）"),
    "mixed": ("2025/2026年混在","2026年（令和8年）"),
    "missing_source": ("未確認・対象外あり","2026年（令和8年）"),
    "missing_target": ("2026年（令和8年）","未確認・対象外あり"),
    "unsupported": ("未確認・対象外あり","2025/2026年混在"),
    "text_year": ("未確認・対象外あり","2026年（令和8年）"),
    "orphan_hidden": ("未確認・対象外あり","2026年（令和8年）"),
    "unknown_id": ("未確認・対象外あり","未確認・対象外あり"),
    "missing_id": ("未確認・対象外あり","未確認・対象外あり"),
    "empty": ("未確認","未取込"),
}
def verify(path):
    actual = audit(path)
    expected = {key: f"原票年分：{x} ｜ 試算対象：{y} ｜ 試算対象年の法令を適用（参考額・未確定）"
                for key,(x,y) in EXPECTED.items()}
    assert actual == expected, (actual,expected)
    return len(expected)

class YearSummaryWorkbook(unittest.TestCase):
    def test_formula_bound_to_numbered_rows_and_unknown_status(self):
        src = Path(__file__).with_name("build_workbook.py")
        import os
        src = Path(os.environ.get("FURU_YEAR_BUILDER",src))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"source.xlsx"
            make(src,path)
            with path.open("rb") as file:
                book=load_workbook(file)
                for sheet in book:
                    f=sheet["A3"].value
                    self.assertIn("COUNT($B$6:$B$105)", f)
                    self.assertIn("COUNTA($B$6:$B$105)<>COUNT($B$6:$B$105)", f)
                    for col in ("L","C"):
                        for year in (2025,2026):
                            segment=(f"SUMPRODUCT(--ISNUMBER($B$6:$B$105),"
                                     f"--ISNUMBER(${col}$6:${col}$105),"
                                     f"--IFERROR(${col}$6:${col}$105={year},FALSE))")
                            self.assertIn(segment,f)
                    self.assertIn("未確認・対象外あり",f)
                    self.assertIn("参考額・未確定",f)
                book.close()

if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="make":make(sys.argv[2],sys.argv[3])
    elif len(sys.argv)>1 and sys.argv[1]=="audit":
        print(json.dumps(audit(sys.argv[2]),ensure_ascii=False,indent=2))
    elif len(sys.argv)>1 and sys.argv[1]=="verify": print("LO actual formula:",verify(sys.argv[2]),"PASS")
    else: unittest.main()

