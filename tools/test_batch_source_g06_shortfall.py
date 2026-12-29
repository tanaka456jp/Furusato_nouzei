"""Synthetic native PDF -> public batch import -> real private edit TSV round trips."""
import csv
import tempfile
import unittest
from pathlib import Path

from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, all_page_rows
from withholding_reader import extract


class G06SourceShortfall(unittest.TestCase):
    def test_no_edit_cannot_replace_the_source_total(self):
        import fitz
        from test_native_personal_relief import NativePersonalReliefMarks
        put = NativePersonalReliefMarks._put
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pdf = folder / "fabricated.pdf"
            with fitz.open() as doc:
                for social, g06 in ((310000,1350000),(310000,1349000),(310000,1350000)):
                    p = doc.new_page(width=595.28,height=841.89)
                    put(p, 50, 25, "令和８年分 給与所得の源泉徴収票", 11)
                    pairs = (("G04",3200000),("G05",2160000),("G06",g06),
                             ("G08",41300),("G26",social),("G46",1040000))
                    for i, (tag, amount) in enumerate(pairs):
                        y = 50 + i*25
                        put(p, 50, y, tag, 11, "helv")
                        put(p, 110, y, str(amount), 11, "helv")
                doc.save(pdf, garbage=4,deflate=True)
            raw = extract(pdf,page_number=2,include_recipient_name=True)
            self.assertEqual(raw["fields"]["deductions_reference"],1349000)
            self.assertEqual(make_automatic_reference(raw,2026),
                             {"status":"HOLD","reason":"SOURCE_DEDUCTIONS_INCONSISTENT"})
            imported = all_page_rows(pdf,2026)
            self.assertEqual([r["STATUS"] for r in imported],["PROVISIONAL","HOLD","PROVISIONAL"])
            def run(rows,i,correction=None):
                src, dst = folder/f"in{i}.tsv", folder/f"out{i}.tsv"
                inputs = [{k:r[k] for k in INPUT_COLUMNS} for r in rows]
                if correction is not None:
                    inputs[1]["EDIT_SOCIAL_INSURANCE"] = correction
                with src.open("w",encoding="ascii",newline="") as f:
                    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
                    w.writeheader(); w.writerows(inputs)
                self.assertEqual(recalculate_file(src,dst),3)
                with dst.open(encoding="ascii",newline="") as f:
                    return list(csv.DictReader(f,delimiter="\t"))
            first = run(imported,1)
            self.assertEqual(first[1]["STATUS"],"HOLD")
            self.assertEqual(first[1]["REASON"],"MORTGAGE_DEDUCTION_DETAIL_REVIEW")
            self.assertIn("EDITOR_ORIG_G06_1349000",first[1]["EDIT_WARNINGS"])
            wrong = run(first,2,309001)
            fixed = run(wrong,3,309000)
            undo = run(fixed,4,310000)
            for held in (first,wrong,undo):
                r=held[1]
                self.assertEqual(r["STATUS"],"HOLD")
                for k in ("REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS):
                    self.assertEqual(r[k],"",k)
            self.assertEqual(fixed[1]["STATUS"],"PROVISIONAL")
            self.assertEqual(fixed[1]["REASON"],"EDIT_SCENARIO")
            self.assertEqual(fixed[1]["TOTAL_DEDUCTIONS"],"1349000")
            for rows in (first,wrong,fixed,undo):
                self.assertEqual(rows[1]["EDIT_WARNINGS"],first[1]["EDIT_WARNINGS"])
                for j in (0,2):
                    self.assertEqual(rows[j],first[j])
                    self.assertEqual(rows[j]["STATUS"],"PROVISIONAL")
                    self.assertEqual(rows[j]["REFERENCE_LIMIT"],str(imported[j]["REFERENCE_LIMIT"]))
