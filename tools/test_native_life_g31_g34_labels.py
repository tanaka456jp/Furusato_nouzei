"""Actual fictional native PDF independently printed life premium subtypes."""
import csv
import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import REPORT_COLUMNS,all_page_rows,write_batch_bridge
from withholding_reader import extract

TAGS = (
    ("G31","旧生命保険料","life_old"),
    ("G32","介護医療保険料","medical_care"),
    ("G33","新個人年金保険料","annuity_new"),
    ("G34","旧個人年金保険料","annuity_old"),
)
# Distinct subtype-specific labels, including official printed full wording.
# No artificial G30 repetition here.
CASES = [
    ("baseline",0,[]),
    ("missing_zero",None,["{label}の金額：０円"]),
    ("valid_positive",12000,["{label}：12000円"]),
    ("valid_positive_full",12000,["{label}の金額：12,000円"]),
    ("blank",0,["{label}の金額：円"]),
    ("positive_vs_zero",0,["{label}の金額：１２０００円"]),
    ("positive_vs_missing",None,["{label}：12,000円"]),
    ("different_positive",12000,["{label}の金額：20000円"]),
    ("zero_vs_positive",12000,["{label}：0円"]),
    ("invalid",0,["{label}の金額：不明"]),
    ("negative",0,["{label}：-1円"]),
    ("ambiguous",0,["{label}：0円","{label}の金額：12,000円"]),
    ("remark",0,["摘要　{label}：12000円"]),
    ("similar_unrelated",0,["{label}契約：12000円"]),
]
CHANGED={"positive_vs_zero","positive_vs_missing","different_positive","zero_vs_positive",
         "invalid","negative","ambiguous"}

def build(pdf,year):
    with fitz.open() as doc:
        font=fitz.Font("cjk").buffer
        for tag,label,field in TAGS:
            for name,premium,labels in CASES:
                p=doc.new_page(width=595,height=842)
                p.insert_font(fontname="FixtureCJK",fontbuffer=font)
                def put(x,y,s):
                    s=str(s);p.insert_text((x,y),s,fontname="FixtureCJK" if not s.isascii() else "helv",fontsize=11)
                put(50,25,f"令和{year-2018}年分 給与所得の源泉徴収票")
                basic=630000 if year==2025 else 670000
                # These synthetic small premiums (12,000) lie below the
                # national deduction limits for the tested existing subtypes.
                life=premium or 0;total=1000000+basic+life
                tax=progressive_income_tax((5200000-total)//1000*1000)*1021//100000*100
                for i,(k,v) in enumerate(zip(("G04","G05","G06","G08","G26","G46","G27"),
                                             (7000000,5200000,total,tax,1000000,basic,life))):
                    put(50,50+i*25,k);put(110,50+i*25,v)
                if premium is not None:put(50,225,tag);put(110,225,premium)
                for i,s in enumerate(labels):put(50,345+i*28,s.format(label=label))
        doc.save(pdf,garbage=4,deflate=True)

def load(path):
    with path.open(encoding="ascii",newline="") as f:return list(csv.DictReader(f,delimiter="\t"))

def run():
    out={}
    with TemporaryDirectory() as td:
      root=Path(td)
      for year in (2025,2026):
        pdf=root/f"{year}.pdf";build(pdf,year)
        digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
        initial=all_page_rows(pdf,year)
        assert len(initial)==len(TAGS)*len(CASES),len(initial)
        bridge=root/f"{year}-import.tsv";write_batch_bridge(initial,bridge);rows=load(bridge)
        stages=[]
        for stage in range(3):
            stages.append(rows)
            if stage==2:break
            inp=root/f"{year}-{stage}-in.tsv";outp=root/f"{year}-{stage}-out.tsv"
            with inp.open("x",encoding="ascii",newline="") as f:
                w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",extrasaction="ignore")
                w.writeheader();w.writerows(rows)
            recalculate_file(inp,outp);rows=load(outp)
        assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
        with fitz.open(pdf) as full:
          for t,(tag,label,field) in enumerate(TAGS):
            for j,(name,premium,labels) in enumerate(CASES):
                i=t*len(CASES)+j
                e=extract(pdf,page_number=i+1)
                one=root/f"{year}-{tag}-{name}.pdf"
                with fitz.open() as doc:
                    doc.insert_pdf(full,from_page=i,to_page=i);doc.save(one)
                single=extract(one)
                stage_rows=[s[i] for s in stages]
                out[f"{year}-{tag}-{name}"]={
                    "field":e["fields"].get(field),"warnings":e["warnings"],
                    "stages":[[r["STATUS"],r["REFERENCE_LIMIT"],r["REASON"],r["EDIT_WARNINGS"],
                               r["FILING_LIMIT"],any(r[k] for k in REPORT_COLUMNS),
                               r["EDIT_"+field.upper()]] for r in stage_rows],
                    "auto":make_automatic_reference(e,year)["status"],
                    "single":[single["fields"].get(field),single["warnings"],
                              make_automatic_reference(single,year)["status"]],
                }
    return out

class NativeLifeG31G34Labels(unittest.TestCase):
    def test_actual_pdf_replay_subtype_contradictions(self):
        results=run()
        self.assertEqual(len(results),112)
        for key,r in results.items():
            year,tag,name=key.split("-",2)
            flag="UNSUPPORTED_"+tag+"_UNPARSED_AMOUNT"
            with self.subTest(year=year,tag=tag,case=name):
                if name in CHANGED:
                    self.assertIsNone(r["field"])
                    self.assertIn(flag,r["warnings"])
                    self.assertEqual(r["auto"],"HOLD")
                    self.assertIsNone(r["single"][0])
                    self.assertIn(flag,r["single"][1])
                    self.assertEqual(r["single"][2],"HOLD")
                    for state,limit,reason,warnings,filing,report,premium in r["stages"]:
                        self.assertIn(flag,warnings.split("|"))
                        self.assertEqual((state,limit,filing,report,premium),("HOLD","","",False,""))
                else:
                    self.assertNotIn(flag,r["warnings"])
                    self.assertNotIn(flag,r["single"][1])
                    self.assertEqual(r["single"][2],"AUTO_REFERENCE")
                    for state,limit,*_ in r["stages"]:
                        self.assertEqual(state,"PROVISIONAL")
if __name__=="__main__":unittest.main()
