"""Synthetic edit echo contract. Actual offline Python producer; VBA boundary is a model, not native Excel."""
import csv
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import batch_manual_edit as editor
from bulk_salary_only import EDIT_COLUMNS, EDIT_FIELDS, pack_editor_source
from recipient_name import encode


def row(page, social=1000000, **extra):
    fields=dict(salary_gross=7000000,salary_reference=5200000,
                income_tax_withheld=284300,social_insurance=social)
    fields.update(extra)
    source=dict(year=2026,format="PDF_TEXT",warnings=[],
                municipality_hint={"class":"STANDARD"},fields=fields)
    return {"PAGE":str(page),"RECIPIENT_NAME_HEX":encode("架空 同名"),
            **{k:str(v) for k,v in pack_editor_source(source,2026).items()}}


def calculate(folder, suffix, submitted):
    inp=folder/(suffix+"in.tsv"); out=folder/(suffix+"out.tsv")
    with inp.open("x",encoding="ascii",newline="") as f:
        w=csv.DictWriter(f,fieldnames=editor.INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
        w.writeheader(); w.writerows(submitted)
    n=editor.recalculate_file(inp,out)
    with out.open(encoding="ascii",newline="") as f:
        result=list(csv.DictReader(f,delimiter="\t"))
    assert len(result)==n==len(submitted)
    return result


def old_identity(submitted, returned):
    return (len(submitted)==len(returned) and
            all(all(a[k]==b[k] for k in ("PAGE","RECIPIENT_NAME_HEX","EDIT_WARNINGS"))
                for a,b in zip(submitted,returned)))


def literal_echo(submitted, returned, *, current_schema=True):
    # Mirrors normalised ASCII integer values emitted by BatchEditedValue and parsed by ParseBatchNumber.
    return current_schema and old_identity(submitted,returned) and all(
        a[k] == b.get(k,"") for a,b in zip(submitted,returned) for k in EDIT_COLUMNS if k != "EDIT_WARNINGS")


class ReturnedEditorNumberTests(unittest.TestCase):
    def test_old_complete_result_still_has_matching_name_page_warnings(self):
        old=[row(1),row(2,1050000)]
        current=[row(1,1100000),row(2,1050000)]
        with TemporaryDirectory() as d:
            previous=calculate(Path(d),"old",old); fresh=calculate(Path(d),"fresh",current)
        self.assertTrue(all(r["STATUS"]=="PROVISIONAL" for r in previous+fresh))
        self.assertNotEqual(previous[0]["REFERENCE_LIMIT"],fresh[0]["REFERENCE_LIMIT"])
        self.assertNotEqual(previous[0]["TOTAL_DEDUCTIONS"],fresh[0]["TOTAL_DEDUCTIONS"])
        self.assertEqual(previous[1],fresh[1])
        self.assertTrue(old_identity(current,previous))
        self.assertFalse(literal_echo(current,previous))
        self.assertTrue(literal_echo(current,fresh))

    def test_blank_zero_changes_and_sheet_positions_fail_before_first_mutation(self):
        a=row(1); a["EDIT_TRIAL_DONATION"]="3000"
        b=row(2); b["EDIT_TRIAL_DONATION"]="5000"
        submitted=[a,b]
        with TemporaryDirectory() as d: output=calculate(Path(d),"pair",submitted)
        self.assertTrue(literal_echo(submitted,output))
        for key,raw in zip(EDIT_COLUMNS[5:],EDIT_FIELDS,strict=True):
            self.assertEqual(key,"EDIT_"+raw.upper())
            for i in (0,1):
                changed=[dict(r) for r in output]
                changed[i][key]="0" if changed[i][key]=="" else ""
                with self.subTest(field=key,row=i):
                    self.assertTrue(old_identity(submitted,changed))
                    self.assertFalse(literal_echo(submitted,changed))

    def test_echo_accepts_python_hold_and_unread_placeholder(self):
        a=row(1); a["EDIT_SOCIAL_INSURANCE"]=""
        b={"PAGE":"2","RECIPIENT_NAME_HEX":"",**dict.fromkeys(EDIT_COLUMNS,"")}
        c=row(3)
        with TemporaryDirectory() as d: out=calculate(Path(d),"mixed",[a,b,c])
        self.assertEqual([r["STATUS"] for r in out],["HOLD","HOLD","PROVISIONAL"])
        self.assertTrue(literal_echo([a,b,c],out))

    def test_stale_year_class_format_and_legacy_header(self):
        now=row(1); now["EDIT_TARGET_YEAR"]="2025"
        with TemporaryDirectory() as d:
            current_result=calculate(Path(d),"now",[now])
            historic=calculate(Path(d),"previous",[row(1)])
        self.assertEqual(current_result[0]["STATUS"],"HOLD")
        self.assertEqual(current_result[0]["REFERENCE_LIMIT"],"")
        self.assertEqual(historic[0]["STATUS"],"PROVISIONAL")
        self.assertTrue(old_identity([now],historic))
        self.assertTrue(literal_echo([now],current_result))
        self.assertFalse(literal_echo([now],historic))
        for key,value in (("EDIT_SOURCE_YEAR","2025"),("EDIT_TARGET_YEAR","2025"),
                          ("EDIT_MUNI_CLASS","DESIGNATED"),("EDIT_FORMAT","PDF_PAGE_SELECTED")):
            changed=dict(historic[0]); changed[key]=value
            self.assertTrue(old_identity([row(1)],[changed]))
            self.assertFalse(literal_echo([row(1)],[changed]))
        self.assertFalse(literal_echo([row(1)], historic, current_schema=False))

    def test_product_runs_full_literal_check_in_recalc_only_before_sheet_change(self):
        path=Path(os.environ.get("FURUSATO_ECHO_VBA", Path(__file__).resolve().parents[1]/"vba/TaxLawUpdater.bas"))
        s=path.read_text("utf8")
        fn=s.split("Private Sub CheckBatchReturnedEditFields(",1)[1].split("End Sub",1)[0]
        self.assertIn("For fieldIndex = 1 To 33",fn)
        self.assertIn("submitted = BatchEditedValue(editor.Cells(row, fieldIndex + 2), fieldIndex)",fn)
        self.assertIn("If fieldIndex <> 5 Then",fn)
        self.assertIn("Case 3, 4\n                    returned = CStr(record(20 + fieldIndex))",fn)
        self.assertIn("returned = vbNullString\n                    If Not IsEmpty(record(20 + fieldIndex)) Then _\n                        returned = Format$(record(20 + fieldIndex), \"0\")",fn)
        self.assertIn("If StrComp(submitted, returned, vbBinaryCompare) <> 0 Then _\n                Err.Raise",fn)
        loader=s.split("Public Function LoadBatchFromTsv(",1)[1].split("End Function",1)[0]
        branch=loader.split("Set editor = ThisWorkbook.Worksheets(\"一括入力修正\")",1)[1]
        leg=branch.split("If expectedCount > 0 Then",1)[1].split("Next index",1)[0]
        self.assertLess(leg.index("If Not withTrial Then _\n            Err.Raise"),leg.index("For index = 1 To rows.Count"))
        self.assertIn("CheckBatchReturnedEditFields editor, index + 5, record",leg)
        self.assertEqual(loader.count("CheckBatchReturnedEditFields "),1)
        at=loader.index("CheckBatchReturnedEditFields ")
        for touch in ("target.Unprotect","changed = True",'target.Range("A6:V105").ClearContents','editor.Range("A6:AI105").ClearContents'):
            self.assertLess(at,loader.index(touch))
        self.assertEqual(len(EDIT_COLUMNS[5:]),28)


if __name__=="__main__":unittest.main()
