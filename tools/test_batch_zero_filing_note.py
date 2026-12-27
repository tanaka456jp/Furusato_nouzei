"""Synthetic import/label contract only: no VBA or Excel execution."""
import csv
from itertools import product
from pathlib import Path
from tempfile import TemporaryDirectory
import re
import unittest
from unittest.mock import patch
from bulk_salary_only import all_page_rows, write_batch_bridge
from test_zero_national_filing_reference import slip


def label_predicate():
    vba=(Path(__file__).resolve().parents[1]/"vba"/"TaxLawUpdater.bas").read_text()
    start=vba.index("' Append guidance to K only.")
    # Both guards are inside the already parsed editor-enabled block.
    assert "If withEdit Then" in vba[vba.index("record(20) = filingLimit"):start]
    assert "Next col" in vba[start-40:start]
    # Stop at the next independent block (legacy-source reimport marker).
    # The K-only guidance is already closed before that block; do not count
    # its separate safety condition as a third visibility guard.
    stop=vba.index("        ' Old EXE / older complete TSV",start)
    excerpt=vba[start:stop]
    assert re.search(r"End If\s+End If\s+End If\s*\Z",excerpt)
    lines=excerpt.replace(" _\n"," ").splitlines()
    guards=[x.strip()[3:-5] for x in lines if x.strip().startswith("If ") and x.strip().endswith(" Then")]
    assert len(guards)==2 and "record(11) = CStr(record(11))" in excerpt
    assert not re.search(r'^\s*record\((?!11\))\d+\)\s*=',excerpt,re.M)
    assert all(msg in excerpt for msg in ("16歳未満人数", "所得金額調整控除","年金","翌年1月1日の住所地","住民税所得割"))
    expr=" and ".join("("+g+")" for g in guards)
    for a,b in ((" And "," and "),(" Or "," or "),(" = "," == "),("CStr(","str("),("CDbl(","float("),("Len(","len(")):
        expr=expr.replace(a,b)
    expr=re.sub(r'(pieces|record)\((\d+)\)',r'\1[\2]',expr)
    return compile(expr,"synthetic_extract_of_two_vba_conditions","eval")


class BatchFilingNote(unittest.TestCase):
    def test_actual_static_guards_against_independent_visibility_table(self):
        code=label_predicate()
        cases=notes=0
        for status,reason,fmt,amt,year,src,tax,ded,levy in product(
                ("HOLD","PROVISIONAL"),("AUTO_SOURCE_ASSUMPTION","AUTO_ONE_STOP_HOUSING","EDIT_SCENARIO"),
                ("PDF_TEXT","PDF_PAGE_SELECTED","STRUCTURED_JSON","TEXT_LABELS"),("",0,14000),
                (2025,2026),(2025,2026),(0,100),(1599999,1600000,1600001),(0,54500)):
            rec={24:fmt,20:amt,3:year,12:src,7:tax,6:ded,5:1600000,16:levy}
            got=eval(code,{"__builtins__":{}},{"str":str,"len":len,"float":float,"status":status,"record":rec,"pieces":{9:reason}})
            want=(status=="PROVISIONAL" and reason=="AUTO_SOURCE_ASSUMPTION" and fmt in ("PDF_TEXT","PDF_PAGE_SELECTED")
                  and amt=="" and year==src==2026 and tax==0 and ded>1600000 and levy>0)
            self.assertEqual(got,want)
            cases+=1;notes+=want
        self.assertEqual((cases,notes),(3456,2))

    def test_transport_has_no_new_column_reason_or_amount(self):
        cases=[]
        for v in (100,0,0):
            x=slip(income_tax_withheld=v);x["format"]="PDF_TEXT";cases.append(x)
        cases[-1]["municipality_hint"]={"class":"UNCERTAIN"}
        with patch("withholding_reader.pdf_page_count",return_value=3),patch("withholding_reader.extract",side_effect=cases):
            rows=all_page_rows(Path("sample.pdf"),2026)
        self.assertEqual([x["STATUS"] for x in rows],["HOLD","PROVISIONAL","PROVISIONAL"])
        self.assertEqual([x["FILING_LIMIT"] for x in rows],["","",""])
        self.assertEqual([x["REFERENCE_LIMIT"] for x in rows],["",14000,14000])
        with TemporaryDirectory() as tmp:
            p=Path(tmp)/"checks.tsv";write_batch_bridge(rows,p)
            with p.open() as t:
                r=csv.DictReader(t,delimiter="\t");actual=list(r)
                self.assertFalse(any("FILING_REASON" in s or "FILING_NOTE" in s for s in r.fieldnames))
                self.assertEqual([x["REASON"] for x in actual],["SOURCE_TAX_NOT_RECONCILED","AUTO_SOURCE_ASSUMPTION","AUTO_SOURCE_ASSUMPTION"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
