"""Synthetic Python-to-Excel batch wire boundary. Native Excel NOT_RUN."""
import csv
import tempfile
import unittest
from pathlib import Path
import re
from bulk_salary_only import write_batch_bridge, COLUMNS, _BATCH_WIRE_REASONS

VBA = Path(__file__).resolve().parents[1] / "vba" / "TaxLawUpdater.bas"

class BatchWireContract(unittest.TestCase):
    def valid(self):
        return dict(zip(COLUMNS,(1,2026,3000000,2020000,1450000,10000,400000,30000,
                                "PROVISIONAL","SALARY_ONLY_HYPOTHESIS")))

    def test_refuse_malformed_values_before_publication(self):
        row=self.valid()
        mutations=[]
        for key in COLUMNS[2:8]:
            for x in (True, False, -1, 10**12+1, 1.5, "12", "PRIVATE_TOKEN", "", None):
                mutations.append({key:x})
        mutations += [{"YEAR":x} for x in (False,2027,"2026","",None)]
        mutations += [{"REASON":x} for x in ("PRIVATE_TOKEN","",None,True,"EDIT_YEAR_INVALID",
                            "EDIT_SOURCE_OR_MUNICIPALITY_INVALID","PDF_G46_AMOUNT_REVIEW")]
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"report.tsv"
            for mutation in mutations:
                with self.subTest(mutation=mutation):
                    out.write_bytes(b"prior")
                    with self.assertRaises(ValueError):
                        write_batch_bridge([row,{**row,"PAGE":2,**mutation}],out)
                    self.assertEqual(out.read_bytes(),b"prior")
                    out.unlink()
                    with self.assertRaises(ValueError):
                        write_batch_bridge([row,{**row,"PAGE":2,**mutation}],out,create_only=True)
                    self.assertFalse(out.exists())

    def test_excel_label_vocabulary_and_holds(self):
        v=VBA.read_text(encoding="utf-8-sig")
        labels=v.split("Private Function BatchReasonLabel",1)[1].split("Private Function ParseBatchNumber",1)[0]
        actual=set()
        for line in labels.splitlines():
            if line.strip().startswith("Case "):
                actual.update(re.findall(r'"([A-Z0-9_]+)"',line))
        self.assertEqual(actual,_BATCH_WIRE_REASONS)
        for code in ("EDIT_YEAR_INVALID","EDIT_SOURCE_OR_MUNICIPALITY_INVALID"):
            self.assertIn(f'If code = "{code}" And status <> "HOLD" Then Exit Function',v)
        self.assertIn('If status <> "HOLD" Or Not HasBatchInvalidSourceMarker(CStr(pieces(24))) Then',v)
        self.assertIn('If Not HasBatchInvalidSourceMarker(CStr(cell.Offset(0, 1).Value2)) Then',v)
        self.assertIn('If IsBatchDisplayOnlySource(raw(4)) Then',v)
        self.assertIn('原票の基礎控除額を確認し、原票を再取込してください。',v)
        self.assertIn('旧形式で原票の控除照合情報がありません。原票を再取込して確認',v)
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"report.tsv"
            rows=[self.valid(),{"PAGE":2,"STATUS":"HOLD","REASON":"EDIT_YEAR_INVALID"},
                  {"PAGE":3,"STATUS":"HOLD","REASON":"EDIT_SOURCE_OR_MUNICIPALITY_INVALID"}]
            write_batch_bridge(rows,out)
            with out.open(newline="",encoding="ascii") as f:
                actual=list(csv.DictReader(f,delimiter="\t"))
            self.assertEqual([x["STATUS"] for x in actual],["PROVISIONAL","HOLD","HOLD"])
            self.assertEqual([x["REFERENCE_LIMIT"] for x in actual],["30000","",""])
    def test_fixed_row_count(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"report.tsv"
            rows=[{**self.valid(),"PAGE":i} for i in range(1,102)]
            with self.assertRaises(ValueError): write_batch_bridge(rows,out)
            self.assertFalse(out.exists())
            write_batch_bridge(rows[:100],out)
            self.assertEqual(len(out.read_text().splitlines()),101)

if __name__=="__main__": unittest.main()
