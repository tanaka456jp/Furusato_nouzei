"""Physical XLSX summary formula fixture; Excel/Windows not run."""
from pathlib import Path
import ast, sys, tempfile, unittest
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill, Protection
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.hyperlink import Hyperlink
H="HOLD／要確認"; P="参考額（仮）"
normal="HOLD（橙色・J/K確認）"; alert="HOLD・未確認あり（J/K確認）"
CASES={
 "duplicate_numeric":([("A",1,P),("B",1,H)],(2,1,1,"原票番号要確認（B列）")),
 "zero_numeric":([("A",0,H)],(1,0,1,"原票番号要確認（B列）")),
 "fraction_numeric":([("A",0.5,P)],(1,1,0,"原票番号要確認（B列）")),
 "missing_one":([("A",2,P)],(1,1,0,"原票番号要確認（B列）")),
 "gap_numeric":([("A",1,P),("B",3,H)],(2,1,1,"原票番号要確認（B列）")),
 "sorted_valid":([("B",2,H),("A",1,P)],(2,1,1,normal)),
 "normal":([("A",1,P),("B",2,H)],(2,1,1,normal)),
 "empty":([],(0,0,0,normal)),
 "case":([("A",1,"hold／要確認")],(1,0,0,alert)),
 "orphan_status":([("A",1,P),(None,None,H)],(1,1,0,alert)),
 "orphan_name":([("A",1,P),("B",None,None)],(1,1,0,alert)),
 "textid":([("A","1",H)],(0,0,0,alert)),
 "blankstate":([("A",1,None)],(1,0,0,alert)),
 "unknown":([("A",1,"HOLD/要確認")],(1,0,0,alert)),
 "row_error":([("A",1,"#VALUE!")],(1,0,0,alert)),
 "mixed":([("A",1,H),("B",2,P),("C",3,None)],(3,1,1,alert)),
 "no_name_number":([(None,1,H)],(1,0,1,normal)), # identity authenticity separate
 "orphan_amount":([("A",1,P)],(1,1,0,alert)),
 "orphan_zero":([],(0,0,0,alert)),
 "orphan_trace":([],(0,0,0,alert)),
 "orphan_error":([],(0,0,0,alert)),
 "isolated_x":([],(0,0,0,alert)), # dedicated has X provenance; formal/min stop at W
}
EXTRA_CELLS={
 "orphan_amount":{"I7":9000}, "orphan_zero":{"I6":0},
 "orphan_trace":{"P104":0}, "orphan_error":{"I6":"#REF!"},
 "isolated_x":{"X104":"synthetic-source-marker"},
}
def formulas(src):
    lines=Path(src).read_text().splitlines()
    tree=ast.parse("\n".join(lines))
    build=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="build")
    start=next(i+1 for i,x in enumerate(lines) if "# Read-only multi-page overview:" in x)
    end=next(i+1 for i,x in enumerate(lines) if "# Batch source-detail editor." in x)
    b=Workbook();s=b.active
    ns=dict(batch=s,Alignment=Alignment,Font=Font,PatternFill=PatternFill,
      Protection=Protection,FormulaRule=FormulaRule,Hyperlink=Hyperlink)
    exec(compile(ast.Module(body=[n for n in build.body if start<n.lineno<end],type_ignores=[]),str(src),"exec"),ns)
    return {k:s[k].value for k in ("D4","F4","G4","H4")}
def make(src,out):
    f=formulas(src); b=Workbook();b.remove(b.active)
    for title,(rows,_) in CASES.items():
        s=b.create_sheet(title)
        for k,v in f.items():s[k]=v
        # The permanent trial formula is not an imported person record.
        s["W105"]='=IF(ISNUMBER(V105),MAX(0,V105-2000),"")'
        for k,v in EXTRA_CELLS.get(title,{}).items():s[k]=v
        for r,(name,num,status) in enumerate(rows,6):
            for c,v in ((1,name),(2,num),(10,status)):
                if v is not None:s.cell(r,c,v)
    b.save(out)
def read(path):
    b=load_workbook(path,data_only=True)
    return {s.title:tuple(s[k].value for k in ("D4","F4","H4","G4")) for s in b}
class Summary(unittest.TestCase):
    def test_exact_count_contract(self):
        f=formulas(Path(__file__).with_name("build_workbook.py"))
        self.assertEqual(f["D4"],'=COUNT(B6:B105)')
        for k,v in (("F4",P),("H4",H)):
            self.assertEqual(f[k],f'=SUMPRODUCT(--ISNUMBER($B$6:$B$105),--IFERROR(EXACT($J$6:$J$105,"{v}"),FALSE))')
        self.assertIn("D4<>F4+H4",f["G4"]);self.assertIn(alert,f["G4"])
        for c in "ACDEFGHIJKLMNOPQRSTUVX":
            self.assertIn(f'(${c}$6:${c}$105<>"")',f["G4"])
        self.assertNotIn("$W$6:$W$105",f["G4"])

    def test_orphan_cases_build_physical_source(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"source.xlsx"
            make(Path(__file__).with_name("build_workbook.py"),path)
            with path.open("rb") as f:
                book=load_workbook(f)
                for title,cells in EXTRA_CELLS.items():
                    for address,value in cells.items():
                        self.assertEqual(book[title][address].value,value)
                    self.assertEqual(book[title]["W105"].data_type,"f")
                    self.assertIn(alert,book[title]["G4"].value)
                self.assertEqual(book["empty"]["W105"].data_type,"f")
                book.close()
if __name__=="__main__":
    if len(sys.argv)>1 and sys.argv[1]=="make":make(sys.argv[2],sys.argv[3])
    elif len(sys.argv)>1 and sys.argv[1]=="verify":
        actual=read(sys.argv[2]);expected={k:v[1] for k,v in CASES.items()}
        print(actual);assert actual==expected,(actual,expected)
    elif len(sys.argv)>1 and sys.argv[1]=="read":print(read(sys.argv[2]))
    else:unittest.main()
