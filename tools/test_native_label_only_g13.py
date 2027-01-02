"""Actual fictional single-slip PDFs and two local TSV no-edit passes."""
import csv,hashlib,json,sys
from tempfile import TemporaryDirectory
from pathlib import Path
import fitz
from withholding_reader import extract
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference

CASES=[
 ("absent",[]),("blank",["配偶者（特別）控除の額："]),("unit",["配偶者（特別）控除の額：円"]),
 ("zero",["配偶者（特別）控除の額：0円"]),("zero_twice",["配偶者（特別）控除の額：0","配偶者(特別)控除の額:０円"]),
 ("positive",["配偶者（特別）控除の額：380000円"]),
 ("group",["配偶者（特別）控除の額：380,000円"]),
 ("ascii",["配偶者(特別)控除の額:380000円"]),
 ("width",["配偶者（特別）控除の額：３８０，０００円"]),
 ("conflict",["配偶者（特別）控除の額：0円","配偶者（特別）控除の額：380000円"]),
 ("invalid",["配偶者（特別）控除の額：不明"]),("question",["配偶者（特別）控除の額：?円"]),
 ("bad_group",["配偶者（特別）控除の額：38,00円"]),("negative",["配偶者（特別）控除の額：-1円"]),
 ("other",["配偶者（特別）控除適用：380000円"]),("remark",["摘要　配偶者（特別）控除の額：380000円"]),
]
def write_pdf(pdf,year):
    with fitz.open() as doc:
        font=fitz.Font("cjk").buffer
        for name,labels in CASES:
            p=doc.new_page(width=595,height=842);p.insert_font(fontname="FixtureCJK",fontbuffer=font)
            def put(y,s):p.insert_text((50,y),s,fontname="FixtureCJK",fontsize=12)
            basic=630000 if year==2025 else 670000
            total=1000000+basic
            tax=progressive_income_tax((5200000-total)//1000*1000)*1021//100000*100
            put(30,f"令和{year-2018}年分 給与所得の源泉徴収票")
            for i,(label,v) in enumerate(zip(("支払金額","給与所得控除後の金額","所得控除の額の合計額","源泉徴収税額","社会保険料等の金額","基礎控除の額"),(7000000,5200000,total,tax,1000000,basic))):
                put(65+i*30,f"{label}：{v}")
            for i,label in enumerate(labels):put(300+i*28,label)
        doc.save(pdf,garbage=4,deflate=True)

def load(path):
    with path.open(encoding="ascii",newline="") as f:return list(csv.DictReader(f,delimiter="\t"))

def run():
    out={}
    with TemporaryDirectory() as td:
      root=Path(td)
      for year in (2025,2026):
        pdf=root/f"{year}.pdf";write_pdf(pdf,year);digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
        initial=all_page_rows(pdf,year)
        assert len(initial)==len(CASES),len(initial)
        bridge=root/f"{year}.tsv";write_batch_bridge(initial,bridge);rows=load(bridge)
        stages=[]
        for stage in range(3):
            stages.append([[r["STATUS"],r["REFERENCE_LIMIT"],r["REASON"],r["EDIT_WARNINGS"],r["FILING_LIMIT"],
                            any(r[k] for k in REPORT_COLUMNS),r["EDIT_SPOUSE_DEDUCTION_REFERENCE"]] for r in rows])
            if stage==2:break
            inp=root/f"{year}-{stage}-in.tsv";outp=root/f"{year}-{stage}-out.tsv"
            with inp.open("x",encoding="ascii",newline="") as f:
                w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",extrasaction="ignore");w.writeheader();w.writerows(rows)
            recalculate_file(inp,outp);rows=load(outp)
        assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
        for i,(name,_) in enumerate(CASES):
            e=extract(pdf,page_number=i+1)
            out[f"{year}-{name}"]={"field":e["fields"].get("spouse_deduction_reference"),"warnings":e["warnings"],"stages":[stage[i] for stage in stages],"auto":make_automatic_reference(e,year)["status"]}
    return out

# Standalone regression and single-document automatic reference route.
import unittest
class NativeLabelOnlyG13(unittest.TestCase):
    def test_label_only_pages_and_replay(self):
        changed={"positive","group","ascii","width","conflict","invalid","question","bad_group","negative"}
        invalid={"invalid","question","bad_group","negative"}
        outcomes=run()
        self.assertEqual(len(outcomes),32)
        for key,result in outcomes.items():
            case=key.split("-",1)[1]
            with self.subTest(case=case):
                self.assertIsNone(result["field"])
                if case in changed:
                    warning=("INVALID_LABELLED_spouse_deduction_reference" if case in invalid else
                             "CONFLICT_spouse_deduction_reference")
                    self.assertIn(warning,result["warnings"])
                    self.assertEqual(result["auto"],"HOLD")
                    for stage in result["stages"]:
                        self.assertEqual(stage[0:2],["HOLD",""])
                        self.assertIn(warning.upper(),stage[3].split("|"))
                        self.assertEqual(stage[4:],["",False,""])
                else:
                    self.assertNotIn("CONFLICT_spouse_deduction_reference",result["warnings"])
                    self.assertNotIn("INVALID_LABELLED_spouse_deduction_reference",result["warnings"])
                    self.assertEqual(result["auto"],"AUTO_REFERENCE")
                    for stage in result["stages"]:
                        self.assertEqual(stage[0:2],["PROVISIONAL","109000"])
                        self.assertEqual(stage[4],"")
    def test_single_pdf_native_label_only(self):
        changed={"positive","group","ascii","width","conflict","invalid","question","bad_group","negative"}
        with TemporaryDirectory() as td:
            root=Path(td)
            for year in (2025,2026):
                pdf=root/f"{year}.pdf";write_pdf(pdf,year)
                with fitz.open(pdf) as full:
                    for i,(case,_) in enumerate(CASES):
                        one=root/f"{year}-{case}.pdf"
                        with fitz.open() as doc:
                            doc.insert_pdf(full,from_page=i,to_page=i);doc.save(one)
                        before=hashlib.sha256(one.read_bytes()).hexdigest()
                        result=extract(one)
                        self.assertIsNone(result["fields"].get("spouse_deduction_reference"))
                        self.assertEqual(make_automatic_reference(result,year)["status"],
                                         "HOLD" if case in changed else "AUTO_REFERENCE")
                        self.assertEqual(hashlib.sha256(one.read_bytes()).hexdigest(),before)

if __name__=="__main__":unittest.main()
