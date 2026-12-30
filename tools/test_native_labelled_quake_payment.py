"""Synthetic native PDF, full batch import and edit, not real slips or Excel."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from bulk_salary_only import all_page_rows,REPORT_COLUMNS,write_batch_bridge

class NativeLabelledQuake(unittest.TestCase):
    def test_preserve_healthy_neighbours_and_original_payment_conflicts(self):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            raise unittest.SkipTest("PyMuPDF and PDFium required") from exc
        with TemporaryDirectory() as tmp:
            root=Path(tmp);pdf=root/"synthetic.pdf"
            with fitz.open() as d:
                font=fitz.Font("cjk").buffer
                for v in (None,48_000,1,0,None):
                    page=d.new_page(width=595,height=842)
                    page.insert_font(fontname="FixtureCJK",fontbuffer=font)
                    lines=["令和８年分 給与所得の源泉徴収票","支払金額：7000000",
                           "給与所得控除後の金額：5200000","所得控除の額の合計額：1670000",
                           "源泉徴収税額：284300","社会保険料等の金額：1000000","基礎控除の額：670000"]
                    if v is not None:
                        lines.append("地震保険料の支払額："+str(v))
                    for i,line in enumerate(lines):
                        page.insert_text((40,35+25*i),line,fontsize=11,fontname="FixtureCJK")
                d.save(str(pdf),garbage=4,deflate=True)
            original=pdf.read_bytes();rows=all_page_rows(pdf,2026)
            write_batch_bridge(rows,root/"import.tsv")
            edit=root/"edit.tsv"
            with edit.open("w",encoding="ascii",newline="") as f:
                w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",extrasaction="ignore")
                w.writeheader();w.writerows(rows)
            recalculate_file(edit,root/"reedit.tsv")
            for path in (root/"import.tsv",root/"reedit.tsv"):
                with path.open(encoding="ascii",newline="") as f:
                    result=list(csv.DictReader(f,delimiter="\t"))
                self.assertEqual([r["STATUS"] for r in result],["PROVISIONAL","HOLD","HOLD","PROVISIONAL","PROVISIONAL"])
                self.assertEqual([r["REFERENCE_LIMIT"] for r in result],["109000","","","109000","109000"])
                for r in result[1:3]:
                    self.assertIn("CONFLICT_EARTHQUAKE_PAID",r["EDIT_WARNINGS"].split("|"))
                    self.assertTrue(all(r[k]=="" for k in ("FILING_LIMIT",*REPORT_COLUMNS)))
            self.assertEqual(original,pdf.read_bytes())
if __name__=="__main__": unittest.main()
