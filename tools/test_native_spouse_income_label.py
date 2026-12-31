"""Known G43 amount conflicts on code-based synthetic native single-person slips."""
import csv, hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path
from automatic_slip_reference import make_automatic_reference
from withholding_reader import extract
from test_native_special_relative_diagnostic import run

# Neither a spouse nor eligibility can be inferred from the salary or a label.
# Tuple: G43 box, separately printed labels, expected direct result, warning.
S = "配偶者の合計所得"
F = "spouse_income_reference"
C = "CONFLICT_" + F
I = "INVALID_LABELLED_" + F
CASES = [
 ("ordinary",None,[],34000,None), ("caption",None,[S],34000,None),
 ("empty-optional",None,[S+"："],34000,None),
 ("unrecognized",None,["対象外の配偶者の合計所得：123450"],34000,None),
 ("code-blank","",[],34000,None),
 ("positive",None,[S+"：123450"],None,C),
 ("positive-blank-g43","",[S+"：123450"],None,C),
 ("positive-damaged-g43","?",[S+"：123450"],None,C),
 ("zero",None,[S+"：0"],34000,None),
 ("spaced-positive",None,[S+" ： 123450"],None,C),
 ("fullwidth",None,[S+"：１２３，４５０"],None,C),
 ("bad-sign",None,[S+"：-100"],None,I),
 ("bad-group",None,[S+"：12,34"],None,I),
 ("bad-damaged",None,[S+"：?"],None,I),
 ("bad-then-good",None,[S+"：?", S+"：123450"],None,I),
 ("conflicting-labels",None,[S+"：123450", S+"：123451"],None,C),
 ("empty-then-positive",None,[S+"：", S+"：123450"],None,C),
 ("equal-num","123450",[S+"：123450"],None,None),
 ("disagreement","123450",[S+"：123451"],None,C),
 ("code-only","123450",[],None,None),
 ("unit-only",None,[S+"：円"],34000,None),
 ("trailing-unit",None,[S+"：123,450円"],None,C),
 ("equal-unit","123450",[S+"：123,450 円"],None,None),
 ("explicit-zero-vs-paid","0",[S+"：123450"],None,C),
 ("positive-vs-zero","123450",[S+"：0"],None,C),
 ("repeat-equal","123450",[S+"：123450", S+"：123450"],None,None),
 ("duplicate-code-conflict","123450/123451",[],None,C),
 ("duplicate-code-with-label","123450/123451",[S+"：123450"],None,C),
 ("bad-then-amount",None,[S+"：1200円円",S+"：0"],None,I),
 ("ordinary-after",None,[],34000,None),
]
def make_doc(path,cases):
    import fitz
    with fitz.open() as doc:
        for name,code,labels,limit,warning in cases:
            page=doc.new_page(width=595,height=842)
            page.insert_font(fontname="CJK",fontbuffer=fitz.Font("cjk").buffer)
            def put(x,y,t,font="helv"):
                page.insert_text((x,y),t,fontname=font,fontsize=11)
            put(50,25,"令和８年分 給与所得の源泉徴収票","CJK")
            for i,(c,v) in enumerate([("G04",3200000),("G05",2160000),("G06",1350000),("G08",41300),("G26",310000),("G46",1040000)]):
                put(50,50+25*i,c);put(115,50+25*i,str(v))
            if code is not None:
                put(50,225,"G43")
                if code:
                    parts=code.split("/")
                    put(115,225,parts[0])
                    if len(parts)>1:
                        put(50,247,"G43");put(115,247,parts[1])
            for i,t in enumerate(labels):put(50,270+25*i,t,"CJK")
        doc.save(path,garbage=4,deflate=True)
def probe():
    base=Path(__file__).resolve().parent
    with tempfile.TemporaryDirectory() as td:
        work=Path(td); pdf=work/"artificial.pdf"; make_doc(pdf,CASES)
        saved=hashlib.sha256(pdf.read_bytes()).digest()
        first,second=run(base,work,pdf)
        assert len(first)==len(second)==len(CASES)
        results={}
        for i,(case,b,r) in enumerate(zip(CASES,first,second),1):
            ex=extract(pdf,page_number=i)
            a=make_automatic_reference(ex,2026)
            results[case[0]]=[a["status"],a.get("limit"),b["STATUS"],b["REFERENCE_LIMIT"],r["STATUS"],r["REFERENCE_LIMIT"],ex["warnings"],ex["fields"].get(F)]
        assert hashlib.sha256(pdf.read_bytes()).digest()==saved
    return results
class SpousePrint(unittest.TestCase):
    def test_coded_native_veto_batch_and_no_edit_recalc(self):
        res=probe()
        for name,code,labels,limit,warn in CASES:
            with self.subTest(name=name):
                status,n,bi,bv,ri,rv,flags,f=res[name]
                self.assertEqual(n,limit)
                self.assertEqual(bv,rv)
                self.assertEqual(bv,str(limit) if limit is not None else "")
                self.assertEqual(bi,ri)
                self.assertEqual(bi,"PROVISIONAL" if limit is not None else "HOLD")
                if warn:
                    self.assertIn(warn,flags)
                    self.assertIsNone(f)
                else:
                    self.assertNotIn(C,flags);self.assertNotIn(I,flags)
                    self.assertEqual(f,123450 if code=="123450" else None)
if __name__=="__main__":
    if "--probe" in sys.argv: print(json.dumps(probe(),ensure_ascii=False,indent=2))
    else:unittest.main()
