"""Anonymous salary-only final-return comparisons; no subject-level facts inferred."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from audit_salary_filing import zero_national_salary_filing_reference
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows, write_batch_bridge


def slip(**update):
    fields = dict(salary_gross=2_400_000, salary_reference=1_600_000,
                  deductions_reference=1_640_000, basic_reference=1_040_000,
                  social_insurance=600_000, income_tax_withheld=0, under16_count=0, income_adjustment=0)
    fields.update(update)
    return dict(year=2026, format="STRUCTURED_JSON", schema="furusato-withholding-extract/v1",
                status="READY_FOR_EXCEL_CROSSCHECK", warnings=[], fields=fields,
                municipality_hint={"class":"STANDARD"})


CHECKS = dict(salary_only_no_pension_or_other_income=True,
              no_other_credits_or_personal_reliefs=True, no_dependents_or_spouse_relief=True,
              under16_count_zero_checked=True, salary_adjustment_zero_checked=True,
              basic_and_social_only_checked=True)


def compared(e, year):
    return make_automatic_reference(e, year, structured_zero_filing_checks=CHECKS)


class ZeroNationalFiling(unittest.TestCase):
    def test_two_components_independently_bound_first_excess_grid_point(self):
        for cls, parts in (("STANDARD",(32700,21800)),("DESIGNATED",(43600,10900))):
            e=slip();e["municipality_hint"]["class"]=cls
            result=compared(e,2026)
            self.assertEqual((result["status"],result["report_trace"]["R_RESIDENT_LEVY"],
                              result["report_trace"]["R_SPECIAL_RATIO_PPM"],result["filing_limit"]),
                             ("AUTO_REFERENCE",sum(parts),900000,14000))
            self.assertIsNone(result["filing_higher_limit"])
            self.assertIn("LOCAL_TAX_RESIDENCE_UNCONFIRMED",result["reason"])
            shares=(6,4) if cls=="STANDARD" else (8,2)
            for amount,ok in ((14000,True),(15000,False)):
                net=amount-2000
                self.assertEqual(all(9*net*s<=20*levy and net*s<=10*levy
                                     for levy,s in zip(parts,shares)),ok)

    def test_withholding_preconditions_and_read_integrity_preserved(self):
        for update in ({"income_tax_withheld":100},{"salary_reference":1_600_001},
                       {"basic_reference":950_000}, {"salary_reference":0}):
            self.assertEqual(compared(slip(**update),2026)["status"],"HOLD")
        e=slip()
        for key in ("salary_gross","salary_reference","deductions_reference","basic_reference",
                    "social_insurance","income_tax_withheld"):
            x=deepcopy(e);del x["fields"][key]
            result=compared(x,2026)
            if key=="basic_reference":
                # The prior structured estimate may assume a missing basic
                # for its distinct one-stop column, never for this reference.
                self.assertIsNone(result.get("filing_limit"))
                x["format"]="PDF_TEXT"
                self.assertEqual(compared(x,2026)["status"],"HOLD")
            else:
                self.assertEqual(result["status"],"HOLD")
        for warnings in (["INVALID_FIELD"],["AMBIGUOUS_DATA"],["INCOMPLETE_OR_UNVERIFIED"],
                         ["BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"]):
            x=deepcopy(e);x["warnings"]=warnings
            self.assertIsNone(compared(x,2026).get("filing_limit"))
        for mode in ("IMAGE_OCR","SCAN_OCR","TEXT_LABELS","PDF_PAGE_SELECTED"):
            x=deepcopy(e);x["format"]=mode
            self.assertIsNone(compared(x,2026).get("filing_limit"))

    def test_missing_family_and_mixed_inputs_not_admitted(self):
        e=slip()
        for change in ({"dependent_general_count":1},{"under16_count":1},
                       {"under16_count":False},{"spouse_income_reference":0},
                       {"mortgage_credit":0},{"life_new":5000},{"income_adjustment":1},
                       {"pension_income":0},{"property_income":1000},
                       {"special_relative_count":1}):
            self.assertIsNone(compared(slip(**change),2026).get("filing_limit"))
        del e["fields"]["under16_count"]
        self.assertIsNone(compared(e,2026).get("filing_limit"))
        for k in ("UNCERTAIN","SPECIAL","",None):
            e=slip();e["municipality_hint"]["class"]=k
            self.assertIsNone(compared(e,2026).get("filing_limit"))
        for soc,total in ((560000,1600000),(590000,1630750)):
            e=slip(social_insurance=soc,deductions_reference=total)
            self.assertIsNone(compared(e,2026).get("filing_limit"))

    def test_structured_scope_never_inferred_or_promoted_from_pdf(self):
        base=slip()
        self.assertIsNone(make_automatic_reference(base,2026).get("filing_limit"))
        for mode in ("PDF_TEXT","PDF_PAGE_SELECTED","TEXT_LABELS","HAND_EDIT","IMAGE_OCR"):
            e=deepcopy(base);e["format"]=mode
            self.assertIsNone(compared(e,2026).get("filing_limit"))
        for key in CHECKS:
            for bad in (False,None,0,1,"true"):
                e=deepcopy(base)
                got=make_automatic_reference(e,2026,structured_zero_filing_checks=CHECKS|{key:bad})
                self.assertIsNone(got.get("filing_limit"))
            checks=CHECKS.copy(); del checks[key]
            self.assertIsNone(make_automatic_reference(base,2026,structured_zero_filing_checks=checks).get("filing_limit"))
        for k in ("status","schema"):
            e=deepcopy(base);del e[k]
            self.assertIsNone(compared(e,2026).get("filing_limit"))
        for k in ("under16_count","income_adjustment"):
            e=deepcopy(base);del e["fields"][k]
            self.assertIsNone(compared(e,2026).get("filing_limit"))
        e=deepcopy(base);e["format"]="PDF_TEXT"
        self.assertIn("FILING_STRUCTURED_G20_G47_AND_OTHER_INCOME_REVIEW",compared(e,2026)["reason"])
        self.assertEqual(compared(e,2026)["limit"],14000)

    def test_actual_structured_reader_and_caller_review(self):
        import json,csv
        from withholding_reader import extract
        with TemporaryDirectory() as tmp:
            for ext in ("json","tsv"):
                p=Path(tmp)/("sample."+ext);fields=slip()["fields"]
                if ext=="json":
                    p.write_text(json.dumps({"schema":"furusato-withholding/v1","fields":fields,"year":2026}))
                else:
                    with p.open("w",newline="") as w:
                        out=csv.writer(w,delimiter="\t");out.writerow(("field","value"))
                        out.writerows([("year",2026),*fields.items()])
                evidence=extract(p)
                self.assertEqual(evidence["fields"]["under16_count"],0)
                # The source alone never confirms January 1 residence or
                # salary-only filing. The comparison explicitly chooses
                # the municipal model, using documented verified inputs.
                self.assertIsNone(compared(evidence,2026).get("filing_limit"))
                evidence["municipality_hint"]={"class":"STANDARD"}
                self.assertIsNone(make_automatic_reference(evidence,2026).get("filing_limit"))
                self.assertEqual(compared(evidence,2026)["filing_limit"],14000)

    def test_source_and_assessment_year_are_not_interchangeable(self):
        e=slip();e["year"]=2025
        e["fields"].update(basic_reference=880000,deductions_reference=1680000,social_insurance=800000)
        self.assertIsNone(compared(e,2026).get("filing_limit"))
        self.assertIsNone(compared(e,2025).get("filing_limit"))
        for yr in (2025,2027,True,"2026"):
            with self.assertRaises(ValueError):
                zero_national_salary_filing_reference(year=yr,salary_income=1600000,
                    basic=1040000,social=600000,municipality="standard")

    def test_independent_national_and_local_scopes(self):
        kw=dict(year=2026,salary_income=1600000,basic=1040000,social=600000,municipality="standard")
        for changes in ({"salary_income":1350000},{"salary_income":4890001},
                        {"salary_income":1600000,"social":560000},
                        {"social":1170000},{"social":-1},
                        {"basic":1040001},{"basic":True},{"municipality":"unknown"}):
            with self.assertRaises(ValueError):zero_national_salary_filing_reference(**(kw|changes))
        # Residents with no assessable levy cannot earn a nontrivial filing
        # reference merely because the national year-end withholding is zero.
        x=slip(social_insurance=1170000,deductions_reference=2210000)
        self.assertIsNone(compared(x,2026).get("filing_limit"))

    def test_three_generated_pdf_pages_to_actual_batch_tsv(self):
        try:
            import fitz
            import pypdfium2
        except ImportError:
            self.skipTest("Requires installed PDFium and synthetic PDF writer")
        import csv
        with TemporaryDirectory() as d:
            p=Path(d)/"fictional.pdf"
            with fitz.open() as doc:
                for n,tax in enumerate((100,0,0)):
                    page=doc.new_page(width=595.28,height=841.89)
                    def put(x,y,data,font="helv",size=9):
                        page.insert_text((x,y),str(data),fontsize=size,fontname=font)
                    put(30,30,"令和８年分 給与所得の源泉徴収票","japan",12)
                    put(22,110,"住所又は居所","japan");put(84,110,"E01")
                    put(142,110,"京都府京都市架空町" if n!=2 else "架空地域","japan")
                    for i,(code,amount) in enumerate((("G04",2400000),("G05",1600000),
                            ("G06",1640000),("G08",tax),("G26",600000),
                            ("G46",1040000),("G20",0))):
                        put(30,180+i*38,code);put(92,180+i*38,amount)
                doc.save(p)
            rows=all_page_rows(p,2026)
            self.assertEqual([(r["STATUS"],r["FILING_LIMIT"]) for r in rows],
                             [("HOLD",""),("PROVISIONAL",""),("PROVISIONAL","")])
            out=Path(d)/"a.tsv";write_batch_bridge(rows,out)
            with out.open() as f:
                self.assertEqual([r["FILING_LIMIT"] for r in csv.DictReader(f,delimiter="\t")],
                                 ["","",""])

    def test_batch_tsv_recheck_independent_people(self):
        case=slip()
        case["format"]="PDF_PAGE_SELECTED"
        case["warnings"]=["MULTIPAGE_SELECTED_PAGE_REVIEW","INCOMPLETE_OR_UNVERIFIED"]
        bad=deepcopy(case);bad["fields"]["income_tax_withheld"]=100
        other=deepcopy(case);other["municipality_hint"]["class"]="UNCERTAIN"
        with patch("withholding_reader.pdf_page_count",return_value=3), patch(
                "withholding_reader.extract",side_effect=[bad,case,other]):
            rows=all_page_rows(Path("synthetic.pdf"),target_year=2026)
        self.assertEqual([(r["STATUS"],r["FILING_LIMIT"]) for r in rows],
                         [("HOLD",""),("PROVISIONAL",""),("PROVISIONAL","")])
        with TemporaryDirectory() as d:
            import csv
            p=Path(d)/"out.tsv"
            write_batch_bridge(rows,p)
            with p.open() as stream:saved=list(csv.DictReader(stream,delimiter="\t"))
            self.assertEqual([r["FILING_LIMIT"] for r in saved],["","",""])

if __name__=="__main__":unittest.main()
