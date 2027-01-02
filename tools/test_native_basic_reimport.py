"""Fictional native G46 source review must survive two unchanged editor passes."""
import csv,hashlib,json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import REPORT_COLUMNS,all_page_rows,write_batch_bridge
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference

CASES=(
 ("normal","correct",[]),
 ("missing",None,[]),
 ("lower","lower",[]),
 ("higher","higher",[]),
 ("zero",0,[]),
 ("other_year","other_year",[]),
 ("wrong_total_other","lower",[]),
 ("blank","blank",[]),
 ("unparsed","?",[]),
 ("label_only_conflict","correct",["基礎控除の額：1"]),
 ("correct_label","correct",["基礎控除の額：{basic}"]),
 ("missing_label",None,["摘要　基礎控除の額：{basic}"]),
)
def build(path,year):
 with fitz.open() as doc:
  font=fitz.Font("cjk").buffer
  for name,g46,labels in CASES:
   p=doc.new_page(width=595,height=842);p.insert_font(fontname="FixtureCJK",fontbuffer=font)
   def put(x,y,s):
    s=str(s);p.insert_text((x,y),s,fontname="FixtureCJK" if not s.isascii() else "helv",fontsize=11)
   put(50,25,f"令和{year-2018}年分 給与所得の源泉徴収票")
   basic=630000 if year==2025 else 670000
   total=1000000+basic
   if name=="wrong_total_other":total-=10000
   tax=progressive_income_tax((5200000-total)//1000*1000)*1021//100000*100
   for i,(k,v) in enumerate(zip(("G04","G05","G06","G08","G26","G27"),(7000000,5200000,total,tax,1000000,0))):
    put(50,50+i*25,k);put(110,50+i*25,v)
   lookup={"correct":basic,"lower":basic-10000,"higher":basic+10000,"other_year":670000 if year==2025 else 630000}
   if g46 is not None:
    put(50,225,"G46")
    if g46!="blank":put(110,225,lookup.get(g46,g46))
   for i,label in enumerate(labels):put(50,345+i*28,label.format(basic=basic))
  doc.save(path,garbage=4,deflate=True)
def load(path):
 with path.open(encoding="ascii",newline="") as f:return list(csv.DictReader(f,delimiter="\t"))
def run():
 results={}
 with TemporaryDirectory() as td:
  root=Path(td)
  for year in (2025,2026):
   pdf=root/f"{year}.pdf";build(pdf,year);oldhash=hashlib.sha256(pdf.read_bytes()).hexdigest()
   for target in ((2025,2026) if year==2025 else (2026,)):
    rows=all_page_rows(pdf,target);assert len(rows)==len(CASES)
    wire=root/f"{year}-{target}-import.tsv";write_batch_bridge(rows,wire);rows=load(wire)
    stages=[]
    for stage in range(3):
     stages.append([[r["STATUS"],r["REFERENCE_LIMIT"],r["REASON"],r["EDIT_WARNINGS"],r["FILING_LIMIT"],
                    any(r[k] for k in REPORT_COLUMNS)] for r in rows])
     if stage==2:break
     inp=root/f"{year}-{target}-{stage}-in.tsv";out=root/f"{year}-{target}-{stage}-out.tsv"
     with inp.open("x",encoding="ascii",newline="") as f:
      w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",extrasaction="ignore");w.writeheader();w.writerows(rows)
     recalculate_file(inp,out);rows=load(out)
    assert hashlib.sha256(pdf.read_bytes()).hexdigest()==oldhash
    for i,(name,_,_) in enumerate(CASES):
     e=extract(pdf,page_number=i+1);a=make_automatic_reference(e,target)
     results[f"{year}-{target}-{name}"]={"basic":e["fields"].get("basic_reference"),"warnings":e["warnings"],
       "auto":[a["status"],a.get("reason")],"stages":[r[i] for r in stages]}
 return results
class NativeBasicReimport(unittest.TestCase):
    def test_pdf_original_basic_review_survives_two_recalculations(self):
        results=run()
        self.assertEqual(len(results),36)
        affected={"missing","lower","higher","zero","other_year","wrong_total_other","missing_label"}
        for key,result in results.items():
            name=key.split("-",2)[2]
            with self.subTest(case=key):
                if name in affected:
                    self.assertEqual(result["auto"],["HOLD","MORTGAGE_BASIC_DEDUCTION_REVIEW"])
                    for status,limit,reason,warnings,filing,trace in result["stages"]:
                        self.assertEqual((status,limit,filing,trace),("HOLD","","",False))
                        self.assertTrue(set(warnings.split("|")) &
                            {"INVALID_EDITOR_SOURCE_REIMPORT","INVALID_EDITOR_LEGACY_SOURCE_REIMPORT"})
                    self.assertEqual(result["stages"][0][2],"MORTGAGE_BASIC_DEDUCTION_REVIEW")
                elif name in {"normal","correct_label"}:
                    self.assertEqual(result["auto"][0],"AUTO_REFERENCE")
                    for status,limit,reason,warnings,filing,trace in result["stages"]:
                        self.assertEqual((status,limit),("PROVISIONAL","109000"))
                        self.assertNotIn("REIMPORT",warnings)
                else:
                    self.assertEqual(result["auto"][0],"HOLD")
                    for status,limit,reason,warnings,filing,trace in result["stages"]:
                        self.assertEqual((status,limit,filing,trace),("HOLD","","",False))
                        self.assertNotIn("REIMPORT",warnings)

if __name__=="__main__":unittest.main()

