"""Native synthetic PDF G29 absence must not become an entered zero on re-edit."""
from __future__ import annotations
import csv
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from batch_manual_edit import INPUT_COLUMNS
from bulk_salary_only import REPORT_COLUMNS

CASES=("valid","absent","blank","unit","zero","small","no_housing_blank",
       "low_inferred_zero","explicit_positive_edit","explicit_zero_edit",
       "clear_other_housing","malformed","malformed_edit")
HOLD_NO_EDIT={"absent","blank","unit","clear_other_housing"}
EXPLICIT={"explicit_positive_edit":"278500","explicit_zero_edit":"0","malformed_edit":"278500"}

def create_fixture(path):
    import fitz
    with fitz.open() as doc:
        for case in CASES:
            page=doc.new_page(width=595,height=842)
            def put(x,y,text,size=9):
                value=str(text)
                page.insert_text((x,y),value,fontsize=size,
                                 fontname="japan" if any(ord(c)>127 for c in value) else "helv")
            put(55,62,"令和8年分",12)
            put(243,63,"給与所得の源泉徴収票",12)
            put(50,88,"支払を受ける者")
            put(50,115,"氏名");put(77,115,"E03",7);put(110,115,"架空氏名",10)
            amounts=(7000000,5200000,1670000,0,1000000,670000)
            if case=="no_housing_blank":
                amounts=(3200000,2160000,1350000,41300,310000,1040000)
            if case=="low_inferred_zero":
                amounts=(1600000,950000,1100000,0,60000,1040000)
            for i,(code,value) in enumerate(zip(("G04","G05","G06","G08","G26","G46"),amounts,strict=True)):
                put(50,147+i*25,code);put(115,147+i*25,value,12)
            if case not in ("absent","explicit_positive_edit","explicit_zero_edit","clear_other_housing"):
                put(50,335,"G29")
                if case=="valid":put(115,335,"278500",12)
                if case=="unit":put(115,335,"円")
                if case=="zero":put(115,335,0,12)
                if case=="small":put(115,335,10000,12)
                if case in ("malformed","malformed_edit"):put(115,335,"X")
            if case!="no_housing_blank":
                put(50,375,"G35");put(115,375,1,12)
                put(50,410,"G36");put(115,410,300000,12)
                for x,token in zip((50,83,119,147,175),("N01","令和","6","1","1"),strict=True):
                    put(x,465,token,10)
            put(50,605,"SYNTHETIC ONLY - NO PERSONAL DATA",9)
        doc.save(path)

def read_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as stream:
        return list(csv.DictReader(stream,delimiter="\t"))

def run_case_matrix(tools,root):
    root.mkdir(parents=True,exist_ok=True)
    fixture=root/"fixture.pdf"
    create_fixture(fixture)
    imported=root/"import.tsv"
    cmd=[sys.executable,str(Path(tools)/"withholding_reader.py")]
    proc=subprocess.run(cmd+["--input",str(fixture),"--output",str(imported),
        "--batch-bridge","--batch-target-year","2026"],capture_output=True,text=True)
    if proc.returncode:raise RuntimeError(f"import failed {proc.stdout} {proc.stderr}")
    rows=read_rows(imported)
    assert len(rows)==len(CASES)
    results=[{"case":case,"import":dict(row)} for case,row in zip(CASES,rows,strict=True)]
    for attempt in range(2):
        if attempt==0:
            for case,row in zip(CASES,rows,strict=True):
                if case in EXPLICIT:row["EDIT_MORTGAGE_CREDIT"]=EXPLICIT[case]
                if case=="clear_other_housing":
                    for key in ("EDIT_MORTGAGE_CLAIM_COUNT","EDIT_MORTGAGE_POSSIBLE_CREDIT","EDIT_MORTGAGE_OCCUPANCY_YEAR"):
                        row[key]=""
        source=root/f"edit{attempt}.tsv";output=root/f"replay{attempt}.tsv"
        with source.open("w",encoding="ascii",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,extrasaction="ignore",delimiter="\t",lineterminator="\n")
            writer.writeheader();writer.writerows(rows)
        before=source.read_bytes()
        proc=subprocess.run(cmd+["--input",str(source),"--output",str(output),"--batch-recalculate"],capture_output=True,text=True)
        if proc.returncode:raise RuntimeError(f"replay failed {proc.stdout} {proc.stderr}")
        assert before==source.read_bytes()
        rows=read_rows(output)
        assert len(rows)==len(CASES)
        for result,row in zip(results,rows,strict=True):result[f"replay{attempt+1}"]=row
    return results

class G29Replay(unittest.TestCase):
    def test_missing_native_applied_credit_is_not_a_zero_scenario(self):
        try: import fitz,pypdfium2
        except ImportError as exc: raise unittest.SkipTest("Independent PDF libraries unavailable") from exc
        import batch_manual_edit
        with TemporaryDirectory() as tmp:
            results=run_case_matrix(Path(batch_manual_edit.__file__).parent,Path(tmp))
        for result in results:
            case=result["case"]
            with self.subTest(case=case):
                if case in HOLD_NO_EDIT:
                    self.assertEqual(result["import"]["STATUS"],"HOLD")
                    for stage in ("replay1","replay2"):
                        row=result[stage]
                        self.assertEqual(row["STATUS"],"HOLD")
                        self.assertEqual(row["EDIT_MORTGAGE_CREDIT"],"")
                        self.assertIn("MORTGAGE_APPLIED_CREDIT_MISSING",row["EDIT_WARNINGS"])
                        self.assertEqual(row["REASON"],"EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
                        self.assertEqual(row["EDIT_WARNINGS"],result["import"]["EDIT_WARNINGS"])
                        for field in ("REFERENCE_LIMIT","FILING_LIMIT","FILING_TRIAL_DONATION","FILING_TRIAL_BURDEN",*REPORT_COLUMNS):
                            self.assertEqual(row[field],"")
                if case in ("valid","explicit_positive_edit","explicit_zero_edit"):
                    for stage in ("replay1","replay2"):
                        self.assertEqual(result[stage]["STATUS"],"PROVISIONAL")
                        self.assertEqual(result[stage]["REFERENCE_LIMIT"],"109000")
                if case in ("zero","small"):
                    # The source actually prints an applied credit of 0 or
                    # 10,000 while the same withholding slip needs 278,500
                    # for zero withheld tax. It is not missing evidence or
                    # an explicit operator correction. The original-source
                    # conflict must remain HOLD through untouched TSV edits.
                    entered = "0" if case=="zero" else "10000"
                    original_warnings=result["import"]["EDIT_WARNINGS"]
                    self.assertIn("INVALID_EDITOR_G29_RECONCILE_2026",original_warnings)
                    for stage in ("import","replay1","replay2"):
                        row=result[stage]
                        self.assertEqual(row["STATUS"],"HOLD")
                        self.assertEqual(row["EDIT_MORTGAGE_CREDIT"],entered)
                        self.assertEqual(row["EDIT_WARNINGS"],original_warnings)
                        self.assertEqual(row["REASON"],"MORTGAGE_ONE_STOP_REQUIRES_INDIVIDUAL_REVIEW" if stage=="import"
                                         else "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
                        for field in ("REFERENCE_LIMIT","FILING_LIMIT","FILING_TRIAL_DONATION",
                                      "FILING_TRIAL_BURDEN",*REPORT_COLUMNS):
                            self.assertEqual(row[field],"")
                if case=="no_housing_blank":
                    for stage in ("import","replay1","replay2"):
                        self.assertEqual(result[stage]["STATUS"],"PROVISIONAL")
                        self.assertEqual(result[stage]["REFERENCE_LIMIT"],"34000")
                if case=="low_inferred_zero":
                    for stage in ("import","replay1","replay2"):
                        self.assertEqual(result[stage]["EDIT_MORTGAGE_CREDIT"],"0")
                if case=="malformed_edit":
                    self.assertEqual(result["replay1"]["STATUS"],"HOLD")
                    self.assertEqual(result["replay2"]["STATUS"],"HOLD")
                if case in EXPLICIT:
                    for stage in ("replay1","replay2"):
                        self.assertEqual(result[stage]["EDIT_MORTGAGE_CREDIT"],EXPLICIT[case])

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--evidence":
        import batch_manual_edit
        output=Path(sys.argv[2]);matrix=run_case_matrix(Path(batch_manual_edit.__file__).parent,output.with_suffix(""))
        output.write_text(json.dumps(matrix,ensure_ascii=False,indent=2))
    else:unittest.main()
