"""Synthetic coded PDF payment labels: veto-only, with no inferred G28."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows, REPORT_COLUMNS, write_batch_bridge
from batch_manual_edit import INPUT_COLUMNS, recalculate_file

# For each claim make an otherwise identical code-only control; the
# printed total includes G28, so the zero-tax source alone cannot validate
# the individual deduction. Text supplies corroboration or a veto only.
CASES = (
    (None, [], None), (None, ["0"], None), (0, ["0"], None),
    (1, ["1"], None), (49999, ["49999"], None),
    (50000, ["50000"], None), (50000, ["50001"], None),
    (48000, ["４８，０００"], None), (48000, ["48000", "48000"], None),
    (48000, [], None),
    (None, ["48000"], "CONFLICT_earthquake_paid"),
    (0, ["48000"], "CONFLICT_earthquake_paid"),
    (48000, ["0"], "CONFLICT_earthquake_paid"),
    (48000, ["47999"], "CONFLICT_earthquake_paid"),
    (48000, ["48001"], "CONFLICT_earthquake_paid"),
    (49999, ["50001"], "CONFLICT_earthquake_paid"),
    (50001, ["50001"], "CONFLICT_earthquake_paid"),
    (None, ["?"], "INVALID_LABELLED_earthquake_paid"),
    (0, [""], "INVALID_LABELLED_earthquake_paid"),
    (0, ["48,00"], "INVALID_LABELLED_earthquake_paid"),
    (48000, ["48000", "0"], "CONFLICT_earthquake_paid"),
    (48000, ["?", "48000"], "INVALID_LABELLED_earthquake_paid"),
    (48000, ["48000", "?"], "INVALID_LABELLED_earthquake_paid"),
)


def write_pages(path, cases):
    import fitz
    with fitz.open() as doc:
        font = fitz.Font("cjk").buffer
        for claim, labels in cases:
            p = doc.new_page(width=595, height=842)
            p.insert_font(fontname="FixtureCJK", fontbuffer=font)
            p.insert_text((50,25),"令和８年分 給与所得の源泉徴収票",fontname="FixtureCJK",fontsize=11)
            tags = [("G04",2000000),("G05",1260000),("G06",1340000+(claim or 0)),
                    ("G08",0),("G26",300000),("G46",1040000)]
            if claim is not None:
                tags.append(("G28",claim))
            for j,(code,value) in enumerate(tags):
                p.insert_text((50,50+30*j),code,fontname="helv",fontsize=11)
                p.insert_text((105,50+30*j),str(value),fontname="helv",fontsize=11)
            for j, label in enumerate(labels):
                p.insert_text((50,300+j*25),"地震保険料の支払額："+label,
                              fontname="FixtureCJK",fontsize=11)
        doc.save(str(path),garbage=4,deflate=True)


class NativeCodedQuakeVeto(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            raise unittest.SkipTest("PyMuPDF and PDFium required") from exc
        cls.tmp=TemporaryDirectory(); cls.addClassCleanup(cls.tmp.cleanup)
        cls.root=Path(cls.tmp.name)
        cls.pdf=cls.root/"synthetic.pdf"
        cls.control=cls.root/"control.pdf"
        write_pages(cls.pdf,[(claim,labels) for claim,labels,_ in CASES])
        write_pages(cls.control,[(claim,[]) for claim,_,_ in CASES])

    def test_label_veto_never_fills_or_changes_coded_value(self):
        original=self.pdf.read_bytes()
        for n,(claim,labels,warning) in enumerate(CASES,1):
            with self.subTest(page=n,claim=claim,labels=labels):
                code=extract(self.control,page_number=n)
                ev=extract(self.pdf,page_number=n)
                self.assertEqual(ev["fields"],code["fields"])
                self.assertNotIn("earthquake_paid",ev["fields"])
                if claim is None:
                    self.assertNotIn("earthquake_deduction_reference",ev["fields"])
                else:
                    self.assertEqual(ev["fields"]["earthquake_deduction_reference"],claim)
                before=make_automatic_reference(code,2026)
                after=make_automatic_reference(ev,2026)
                if warning is None:
                    self.assertEqual(ev,code)
                    self.assertEqual(after,before)
                else:
                    self.assertIn(warning,ev["warnings"])
                    self.assertEqual(ev["status"],"REQUIRES_REVIEW")
                    self.assertEqual(after["status"],"HOLD")
                    self.assertNotIn("limit",after)
        self.assertEqual(original,self.pdf.read_bytes())

    def test_batch_and_reedit_keep_explicit_conflict_and_do_not_affect_other_rows(self):
        rows=all_page_rows(self.pdf,2026)
        controls=all_page_rows(self.control,2026)
        self.assertEqual(len(rows),len(CASES))
        write_batch_bridge(rows,self.root/"import.tsv")
        edit=self.root/"edit.tsv"
        with edit.open("w",encoding="ascii",newline="") as f:
            w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",extrasaction="ignore")
            w.writeheader();w.writerows(rows)
        recalculate_file(edit,self.root/"reedit.tsv")
        with (self.root/"reedit.tsv").open(encoding="ascii",newline="") as f:
            reedit=list(csv.DictReader(f,delimiter="\t"))
        for n,((claim,labels,warning),observed,control,edited) in enumerate(zip(CASES,rows,controls,reedit),1):
            with self.subTest(page=n,claim=claim,labels=labels):
                if warning is None:
                    self.assertEqual(observed,control)
                else:
                    for r in (observed,edited):
                        self.assertEqual(r["STATUS"],"HOLD")
                        self.assertTrue(all(r[k]=="" for k in ("REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS)))
                        self.assertIn(warning.upper(),r["EDIT_WARNINGS"].split("|"))
                self.assertEqual(edited["PAGE"],str(n))

    def test_single_pdf_cli_has_no_auto_amount_or_premium_inference(self):
        src=self.root/"one.pdf";write_pages(src,[(None,["48000"])])
        out=self.root/"single.json"; bridge=self.root/"single.tsv"
        original=src.read_bytes()
        run=subprocess.run([sys.executable,str(Path(__file__).with_name("withholding_reader.py")),
                 "--input",str(src),"--output",str(out),"--bridge",str(bridge),"--auto-reference-year","2026"],
                 capture_output=True,text=True)
        self.assertEqual(run.returncode,0,(run.stdout,run.stderr))
        ev=json.loads(out.read_text(encoding="utf-8"))
        self.assertIn("CONFLICT_earthquake_paid",ev["warnings"])
        self.assertEqual(ev["automatic_reference"]["status"],"HOLD")
        self.assertNotIn("earthquake_paid",ev["fields"])
        self.assertNotIn("earthquake_deduction_reference",ev["fields"])
        wire=bridge.read_text(encoding="utf-8")
        self.assertIn("AUTO_STATUS\tHOLD",wire)
        self.assertNotIn("AUTO_LIMIT\t",wire)
        self.assertEqual(original,src.read_bytes())

if __name__=="__main__":unittest.main()
