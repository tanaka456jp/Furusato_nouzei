"""Synthetic same-year G47 positive pathways; no private tax slips."""
import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from copy import deepcopy
from audit_withholding_reconciliation import progressive_income_tax
from automatic_slip_reference import make_automatic_reference
from batch_source_deductions import reviewed_positive_salary_adjustment, reconcile_mortgage_deductions
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import pack_editor_source
from withholding_reader import extract


def source(gross=9_000_000, year=2026, family="under16_count", fmt="STRUCTURED_JSON"):
    adjust=(min(gross,10_000_000)-8_500_000+9)//10
    salary=gross-1_950_000-adjust
    basic=(630_000 if salary<=6_550_000 else 580_000) if year==2025 else (670_000 if salary<=6_550_000 else 620_000)
    total=1_000_000+basic+(630_000 if family=="dependent_special_count" else 0)
    taxable=max(0,salary-total)//1000*1000
    fields=dict(salary_gross=gross,salary_reference=salary,social_insurance=1_000_000,
                basic_reference=basic,deductions_reference=total,
                income_tax_withheld=progressive_income_tax(taxable)*1021//100000*100,
                income_adjustment=adjust, **{family:1})
    return dict(year=year,fields=fields,format=fmt,warnings=[],municipality_hint={"class":"STANDARD"})


class G47Tests(unittest.TestCase):
    def test_g47_threshold_cap_and_years(self):
        for year in (2025,2026):
            for gross in (8_500_001,8_500_009,8_500_010,8_500_011,8_800_000,
                          9_999_999,10_000_000,10_000_001,20_000_000):
                for family in ("under16_count","dependent_special_count"):
                    item=source(gross,year,family)
                    f=item["fields"]
                    self.assertEqual(reviewed_positive_salary_adjustment(f,year,year),f["income_adjustment"])
                    auto=make_automatic_reference(item,year)
                    self.assertEqual(auto["status"],"AUTO_REFERENCE",auto)
                    self.assertEqual(auto["salary_income"],f["salary_reference"])
                    self.assertEqual(auto["report_trace"]["R_RESIDENT_DEDUCTIONS"],
                                     1_430_000+(450_000 if family=="dependent_special_count" else 0))
                    self.assertIn("UNDER23_SALARY_ADJUSTMENT_ASSUMED",auto["reason"])
                    self.assertNotIn("VERIFIED",auto["status"])
                    self.assertEqual(f["deductions_reference"],f["basic_reference"]+1_000_000+
                                     (630_000 if family=="dependent_special_count" else 0))
    def test_unverified_and_conflicting_evidence(self):
        bad=[]
        for change in (
            {"under16_count":0},{"under16_count":True},{"under16_count":1.0},
            {"under16_count":31},{"under16_count":0,"dependent_general_count":1,"under23_life_eligible_flag":1},
            {"under16_count":1,"dependent_special_count":30},
            {"income_adjustment":49_999},{"income_adjustment":50_001},
            {"income_adjustment":50_000.0},{"income_adjustment":True},
            {"salary_reference":7_000_001},{"mortgage_credit":1},{"spouse_eligibility_flag":1},
            {"special_relative_count":1},{"deductions_reference":1_670_000},
            {"income_tax_withheld":11},
        ):
            item=source();item["fields"].update(change);bad.append((item,2026))
        item=source();del item["fields"]["under16_count"];bad.append((item,2026))
        bad += [(source(year=2025),2026),(source(fmt="PDF_TEXT"),2026),(source(fmt="PDF_PAGE_SELECTED"),2026)]
        item=source();item["warnings"]=["INVALID_MULTIFORM_income_adjustment"];bad.append((item,2026))
        item=source();item["warnings"]=["BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"];bad.append((item,2026))
        for item,target in bad:
            result=make_automatic_reference(item,target)
            self.assertEqual(result["status"],"HOLD",result)
            self.assertNotIn("limit",result)
    def test_actual_structured_reader_positive_under16(self):
        item=source(8_500_001)
        with TemporaryDirectory() as td:
            p=Path(td)/"slip.json"
            p.write_text(json.dumps(dict(schema="furusato-withholding/v1",year=2026,fields=item["fields"])))
            report=extract(p)
            self.assertEqual(report["warnings"],[])
            result=make_automatic_reference(report,2026)
            self.assertEqual(result["status"],"AUTO_REFERENCE",result)
            self.assertEqual(result["salary_income"],6_550_000)

    def test_structured_family_evidence_is_not_dropped(self):
        for suffix,delimiter in ((".json",None),(".tsv","\t"),(".csv",",")):
            for variation,want in (
                ({"under23_life_eligible_flag":0},"HOLD"),
                ({"dependent_special_count":True},"HOLD"),
                ({"dependent_special_count":31},"HOLD"),
                ({"dependent_special_count":1},"HOLD"), # source G06 lacks this deduction
                ({"under23_life_eligible_flag":1},"AUTO_REFERENCE"),
                ({"dependent_general_count":0},"AUTO_REFERENCE"),
            ):
                rec=source();rec["fields"].update(variation)
                with TemporaryDirectory() as td:
                    p=Path(td)/("slip"+suffix)
                    if delimiter is None:
                        p.write_text(json.dumps(dict(schema="furusato-withholding/v1",year=2026,fields=rec["fields"])))
                    else:
                        with p.open("w",encoding="ascii",newline="") as f:
                            w=csv.writer(f,delimiter=delimiter)
                            w.writerow(["field","value"]);w.writerow(["year","2026"])
                            w.writerows(rec["fields"].items())
                    e=extract(p)
                    result=make_automatic_reference(e,2026)
                    self.assertEqual(result["status"],want,(suffix,variation,e,result))
                    for key,value in variation.items():
                        if type(value) is int:
                            self.assertEqual(e["fields"][key],value)
                        else:
                            self.assertIn("INVALID_STRUCTURED_FIELD",e["warnings"])
                    if want=="HOLD":self.assertNotIn("limit",result)

    def test_real_editor_rows_preserve_entered_tax_and_valid_sibling(self):
        records=[source(fmt="PDF_TEXT"),source(fmt="PDF_TEXT"),source(fmt="PDF_TEXT",family="dependent_special_count"),source(fmt="PDF_TEXT")]
        del records[1]["fields"]["under16_count"]
        records[3]["fields"]["income_adjustment"]=49_999
        with TemporaryDirectory() as td:
            i=Path(td)/"edit.tsv";o=Path(td)/"result.tsv"
            with i.open("w",encoding="ascii",newline="") as f:
                w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n");w.writeheader()
                for idx,item in enumerate(records,1):
                    w.writerow(dict(PAGE=idx,RECIPIENT_NAME_HEX="",**pack_editor_source(item,2026)))
            self.assertEqual(recalculate_file(i,o),4)
            with o.open(encoding="ascii",newline="") as f: rows=list(csv.DictReader(f,delimiter="\t"))
            self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","PROVISIONAL","HOLD"],rows)
            self.assertEqual(rows[1]["REASON"],"EDIT_INCOME_ADJUSTMENT_REVIEW")
            for idx in (0,2):
                self.assertEqual(int(rows[idx]["SOURCE_TAX"]),records[idx]["fields"]["income_tax_withheld"])
                self.assertEqual(int(rows[idx]["EDIT_INCOME_ADJUSTMENT"]),50_000)
                self.assertEqual(int(rows[idx]["SALARY_INCOME"]),7_000_000)
                self.assertEqual(int(rows[idx]["TOTAL_DEDUCTIONS"]),records[idx]["fields"]["deductions_reference"])
            for idx in (1,3):
                self.assertEqual(rows[idx]["REFERENCE_LIMIT"],"")
                self.assertEqual(rows[idx]["FILING_LIMIT"],"")
                self.assertEqual(int(rows[idx]["EDIT_INCOME_ADJUSTMENT"]),records[idx]["fields"]["income_adjustment"])


if __name__=="__main__":unittest.main()
