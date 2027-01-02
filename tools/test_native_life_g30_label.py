"""Fictional physical PDF G30 labels: conflicting evidence is never a premium."""
import csv
import hashlib
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import fitz
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, all_page_rows, write_batch_bridge
from withholding_reader import extract

FLAG = "UNSUPPORTED_G30_UNPARSED_AMOUNT"
CASES = [
    ("none", 0, []), ("missing", None, []),
    ("same_zero", 0, ["新生命保険料：0円"]),
    ("missing_zero", None, ["新生命保険料の金額：０円"]),
    ("blank", None, ["新生命保険料の金額："]),
    ("unit", 0, ["新生命保険料：円"]),
    ("positive_short", 0, ["新生命保険料：12000"]),
    ("positive_full", 0, ["新生命保険料の金額：12,000円"]),
    ("missing_positive", None, ["新生命保険料の金額：１２０００円"]),
    ("invalid", 0, ["新生命保険料：不明"]),
    ("question", None, ["新生命保険料の金額：？円"]),
    ("bad_group", 0, ["新生命保険料：12,00円"]),
    ("negative", 0, ["新生命保険料の金額：-1円"]),
    ("contradictory", 0, ["新生命保険料：0円", "新生命保険料の金額：12000円"]),
    ("same_twice", 0, ["新生命保険料：0円", "新生命保険料の金額：０円"]),
    ("other_label", 0, ["新生命保険料契約：12000円"]),
    ("remark", 0, ["摘要　新生命保険料：12000円"]),
    ("known_positive", 12000, []),
    ("same_positive", 12000, ["新生命保険料の金額：12,000円"]),
    ("same_positive_short", 12000, ["新生命保険料：12000"]),
    ("same_positive_blank", 12000, ["新生命保険料の金額："]),
    ("positive_zero", 12000, ["新生命保険料：0円"]),
    ("other_positive", 12000, ["新生命保険料の金額：20000円"]),
    ("positive_invalid", 12000, ["新生命保険料の金額：不明"]),
]
CHANGED = {
    "positive_short", "positive_full", "missing_positive", "invalid",
    "question", "bad_group", "negative", "contradictory", "positive_zero",
    "other_positive", "positive_invalid",
}

def build(pdf, year):
    with fitz.open() as doc:
        font = fitz.Font("cjk").buffer
        for name, premium, labels in CASES:
            p = doc.new_page(width=595, height=842)
            p.insert_font(fontname="FixtureCJK", fontbuffer=font)
            def put(x, y, s):
                s = str(s)
                p.insert_text((x, y), s, fontname="FixtureCJK" if not s.isascii() else "helv", fontsize=11)
            put(50, 25, f"令和{year-2018}年分 給与所得の源泉徴収票")
            basic = 630000 if year == 2025 else 670000
            # Independent source fixture is below both relevant small-premium
            # thresholds. National deduction equals this fictional premium.
            life = premium or 0
            total = 1000000 + basic + life
            tax = progressive_income_tax((5200000-total)//1000*1000)*1021//100000*100
            for i,(k,v) in enumerate(zip(("G04","G05","G06","G08","G26","G46","G27"),
                                           (7000000,5200000,total,tax,1000000,basic,life))):
                put(50,50+i*25,k);put(110,50+i*25,v)
            if premium is not None:
                put(50,225,"G30");put(110,225,premium)
            for i,label in enumerate(labels):
                put(50,345+i*28,label)
        doc.save(pdf,garbage=4,deflate=True)

def load(path):
    with path.open(encoding="ascii",newline="") as f:
        return list(csv.DictReader(f,delimiter="\t"))

def run():
    out={}
    with TemporaryDirectory() as td:
        root=Path(td)
        for year in (2025,2026):
            pdf=root/f"{year}.pdf";build(pdf,year)
            before=hashlib.sha256(pdf.read_bytes()).hexdigest()
            wire=root/f"{year}-import.tsv"
            rows=all_page_rows(pdf,year)
            assert len(rows)==len(CASES)
            write_batch_bridge(rows,wire);rows=load(wire)
            stages=[]
            for stage in range(3):
                stages.append([[r["STATUS"],r["REFERENCE_LIMIT"],r["REASON"],
                                r["EDIT_WARNINGS"],r["FILING_LIMIT"],
                                any(r[k] for k in REPORT_COLUMNS),r["EDIT_LIFE_NEW"]] for r in rows])
                if stage==2:break
                inp=root/f"{year}-{stage}.tsv";outp=root/f"{year}-{stage}-out.tsv"
                with inp.open("x",encoding="ascii",newline="") as f:
                    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",extrasaction="ignore")
                    w.writeheader();w.writerows(rows)
                recalculate_file(inp,outp);rows=load(outp)
            assert hashlib.sha256(pdf.read_bytes()).hexdigest()==before
            with fitz.open(pdf) as full:
                for i,(name,premium,labels) in enumerate(CASES):
                    e=extract(pdf,page_number=i+1)
                    one=root/f"{year}-{name}.pdf"
                    with fitz.open() as doc:
                        doc.insert_pdf(full,from_page=i,to_page=i);doc.save(one)
                    single=extract(one)
                    out[f"{year}-{name}"]={
                        "field":e["fields"].get("life_new"),"warnings":e["warnings"],
                        "stages":[s[i] for s in stages],
                        "auto":make_automatic_reference(e,year)["status"],
                        "single":[single["fields"].get("life_new"),single["warnings"],
                                  make_automatic_reference(single,year)["status"]],
                    }
    return out

class NativeLifeG30LabelConflict(unittest.TestCase):
    def test_actual_pdf_and_two_tsv_recalculations(self):
        results=run()
        self.assertEqual(len(results),48)
        for key,r in results.items():
            year,name=key.split("-",1)
            with self.subTest(year=year,case=name):
                if name in CHANGED:
                    self.assertIsNone(r["field"])
                    self.assertIn(FLAG,r["warnings"])
                    self.assertEqual(r["auto"],"HOLD")
                    self.assertIsNone(r["single"][0])
                    self.assertIn(FLAG,r["single"][1])
                    self.assertEqual(r["single"][2],"HOLD")
                    for state,limit,reason,warnings,filing,report,premium in r["stages"]:
                        self.assertIn(FLAG,warnings.split("|"))
                        self.assertEqual((state,limit,filing,report,premium),("HOLD","","",False,""))
                else:
                    self.assertNotIn(FLAG,r["warnings"])
                    self.assertNotIn(FLAG,r["single"][1])
                    if name in {"none","missing","same_zero","missing_zero","blank","unit",
                                "same_twice","other_label","remark"}:
                        for state,limit,*_ in r["stages"]:
                            self.assertEqual((state,limit),("PROVISIONAL","109000"))
                    elif year=="2025":
                        self.assertEqual(r["field"],12000)
                        for state,limit,*_ in r["stages"]:
                            self.assertEqual(state,"PROVISIONAL")
if __name__=="__main__":
    unittest.main()
