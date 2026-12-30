from pathlib import Path
import csv, subprocess, sys, tempfile, json, unittest
from bulk_salary_only import native_hold_reason, all_page_rows, write_batch_bridge
ROOT=Path(__file__).resolve().parent
cases=("ordinary","count","deduction","both","count_and_other","count_and_missing_tax","positive","zero_unit")
def make_pdf(path):
    try:
        import fitz, pypdfium2
    except ImportError as exc:
        raise unittest.SkipTest("Synthetic PDF writer and PDFium required") from exc
    with fitz.open() as d:
        for mode in cases:
            p=d.new_page(width=595,height=842)
            p.insert_font(fontname="CJK",fontbuffer=fitz.Font("cjk").buffer)
            def put(x,y,text,face="helv"):
                p.insert_text((x,y),text,fontname=face,fontsize=11)
            put(50,25,"令和８年分 給与所得の源泉徴収票","CJK")
            for i,(code,v) in enumerate((("G04",3200000),("G05",2160000),("G06",1350000),
                                        ("G08",41300),("G26",310000),("G46",1040000))):
                put(50,50+25*i,code); put(110,50+25*i,"?" if mode=="count_and_missing_tax" and code=="G08" else str(v))
            if mode in ("count","both","count_and_other","count_and_missing_tax","positive","zero_unit"):
                put(50,230,"G72"); put(110,230,"1" if mode=="positive" else "０人" if mode=="zero_unit" else "?",
                                      "CJK" if mode=="zero_unit" else "helv")
            if mode in ("deduction","both"):
                put(50,265,"G74"); put(110,265,"?")
            if mode=="count_and_other":
                put(50,300,"G47"); put(110,300,"?")
        d.save(str(path))
def read(p):
    with p.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f,delimiter="\t"))
def run(base,folder,pdf):
    cli=base/"withholding_reader.py"
    first=folder/"first.tsv"; rec=folder/"recalc.tsv"; edit=folder/"edit.tsv"
    def call(src,dst,*args):
        x=subprocess.run([sys.executable,str(cli),"--input",str(src),"--output",str(dst),*args],capture_output=True,text=True)
        if x.returncode:raise RuntimeError(x.stdout+x.stderr)
    call(pdf,first,"--batch-bridge","--batch-target-year","2026")
    original=read(first)
    cols=subprocess.check_output([sys.executable,"-c","from batch_manual_edit import INPUT_COLUMNS;import json;print(json.dumps(INPUT_COLUMNS))"],cwd=base,text=True)
    with edit.open("x",encoding="ascii",newline="") as f:
        w=csv.DictWriter(f,fieldnames=json.loads(cols),delimiter="\t",lineterminator="\n",extrasaction="ignore")
        w.writeheader();w.writerows(original)
    call(edit,rec,"--batch-recalculate")
    return original,read(rec)
class SpecialRelativeDiagnosticTests(unittest.TestCase):
    def test_specific_reason_only_for_confirmed_reader_diagnostic(self):
        count = "AMBIGUOUS_special_relative_count"
        amount = "AMBIGUOUS_special_relative_deduction_reference"
        for warnings in ([count], [amount], [count,amount]):
            self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":warnings}),
                             "PDF_SPECIAL_RELATIVE_BOX_REVIEW")
            for fmt in ("STRUCTURED_JSON","STRUCTURED_TEXT","TEXT_LABELS"):
                self.assertEqual(native_hold_reason({"format":fmt,"warnings":warnings}),"AUTO_SOURCE_HOLD")
            self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[*warnings,"UNSUPPORTED_G47_UNPARSED_AMOUNT"]}),
                             "PDF_MULTIPLE_SOURCE_REVIEW")
        self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":["FAKE_SPECIAL_RELATIVE"]}),
                         "AUTO_SOURCE_HOLD")
        fields = dict(salary_gross=3200000,salary_reference=2160000,
                      deductions_reference=1350000,income_tax_withheld=41300,
                      social_insurance=310000)
        self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[count],
                                             "fields":fields}),"PDF_SPECIAL_RELATIVE_BOX_REVIEW")
        for key in fields:
            absent = {k:v for k,v in fields.items() if k!=key}
            self.assertEqual(native_hold_reason({"format":"PDF_TEXT","warnings":[count],
                                                 "fields":absent}),"PDF_MULTIPLE_SOURCE_REVIEW")


    def test_pdf_import_and_no_edit_recalc(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);pdf=folder/"synthetic.pdf";make_pdf(pdf)
            original=pdf.read_bytes()
            first, second=run(ROOT,folder,pdf)
            self.assertEqual(pdf.read_bytes(),original)
            for phase,rows in (("import",first),("recalc",second)):
                self.assertEqual(len(rows),len(cases))
                for case,row in zip(cases,rows):
                    with self.subTest(phase=phase,case=case):
                        if case in ("count","deduction","both"):
                            self.assertEqual(row["STATUS"],"HOLD")
                            self.assertEqual(row["REFERENCE_LIMIT"],"")
                            self.assertEqual(row["REASON"],"PDF_SPECIAL_RELATIVE_BOX_REVIEW")
                        elif case in ("count_and_other","count_and_missing_tax","positive"):
                            self.assertEqual(row["STATUS"],"HOLD")
                            self.assertNotEqual(row["REASON"],"PDF_SPECIAL_RELATIVE_BOX_REVIEW")
                        else:
                            self.assertEqual(row["STATUS"],"PROVISIONAL")
                            self.assertEqual(row["REFERENCE_LIMIT"],"34000")

    def test_writer_and_excel_consumer_reject_status_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp);pdf=folder/"synthetic.pdf";make_pdf(pdf)
            ordinary=all_page_rows(pdf,target_year=2026)[0]
            self.assertEqual(ordinary["STATUS"],"PROVISIONAL")
            ordinary["REASON"]="PDF_SPECIAL_RELATIVE_BOX_REVIEW"
            output=folder/"bad.tsv"
            with self.assertRaisesRegex(ValueError,"FIELD_DIAGNOSTIC_REQUIRES_HOLD"):
                write_batch_bridge([ordinary],output)
            self.assertFalse(output.exists())
    def test_excel_consumer_rejects_status_mismatch(self):
        vba=(ROOT.parent/"vba"/"TaxLawUpdater.bas").read_text(encoding="utf-8")
        guard=vba.split("Private Function BatchWireReasonAllowed",1)[1].split("End Function",1)[0]
        check='If code = "PDF_SPECIAL_RELATIVE_BOX_REVIEW" And status <> "HOLD" Then Exit Function'
        self.assertIn(check,guard)
        self.assertLess(guard.index(check),guard.index('If Not (code Like'))
        labels=vba.split("Private Function BatchReasonLabel",1)[1].split("End Function",1)[0]
        line=labels.split('Case "PDF_SPECIAL_RELATIVE_BOX_REVIEW"',1)[1].split('Case "',1)[0]
        for item in ("G72","G74","原票","再取込"):
            self.assertIn(item,line)


if __name__=="__main__":
    unittest.main()
