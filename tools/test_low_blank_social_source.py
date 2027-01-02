"""Reconcile a plausible exemption with the observed source. Synthetic inputs only."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows, evaluate_page, write_batch_bridge
import test_native_personal_relief as fixture_module
from test_source_basic_reference import evidence


class BlankSocialExemption(unittest.TestCase):
    @staticmethod
    def sample(year=2026, income=100000):
        basic, gross_deduction = (1040000, 740000) if year == 2026 else (950000, 650000)
        x = evidence(year, income+gross_deduction, income, basic, 0, 0)
        x["format"]="PDF_TEXT"
        x["warnings"]=["BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"]
        return x

    def test_low_income_exemption_does_not_skip_source_tax_or_other_deductions(self):
        for y in (2025,2026):
            for income in (0, 1000, 449999, 450000):
                ok = self.sample(y, income)
                for value in (None, 0):
                    if value is None: ok["fields"].pop("life_deduction_reference", None)
                    else: ok["fields"]["life_deduction_reference"] = value
                    self.assertEqual(evaluate_page(1,ok)["REFERENCE_LIMIT"], 0)
                    trace = make_automatic_reference(ok,y)
                    self.assertEqual((trace["status"], trace["limit"]),("AUTO_REFERENCE",0))
                    self.assertIn("BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO", trace["reason"])
                for mutation in (
                    {"deductions_reference":ok["fields"]["basic_reference"] + 1},
                    {"deductions_reference":ok["fields"]["basic_reference"] - 1},
                    {"life_deduction_reference":1}, {"life_deduction_reference":False},
                    {"social_insurance":1, "deductions_reference":ok["fields"]["basic_reference"]+1},
                    {"life_new":True}, {"under16_count":-1}, {"old_long_premium_reference":1}):
                    bad=dict(ok, fields={**ok["fields"], **mutation})
                    with self.subTest(y=y, income=income, mutation=mutation):
                        direct=evaluate_page(1,bad)
                        reviewed=make_automatic_reference(bad,y)
                        self.assertEqual((direct["STATUS"],direct["REFERENCE_LIMIT"]),("HOLD",""))
                        self.assertEqual(reviewed["status"],"HOLD")
                        self.assertNotIn("limit",reviewed)
                # Other actual or possible special treatment remains on its
                # existing route, not an inference from merely withholding 0.
                upper=self.sample(y,450001)
                self.assertEqual(evaluate_page(1,upper)["STATUS"],"HOLD")

    def test_r7_gross_carried_to_r8_new_salary_exemption_requires_source_match(self):
        # R7 source: regular 650k minimum; R8 projection: 740k minimum.
        # The source basic and insurance amounts remain R7 values.
        for source_income,target_income in ((450001,360001),(505000,415000),(540000,450000)):
            source=self.sample(2025,source_income)
            self.assertEqual(evaluate_page(1,source)["STATUS"],"HOLD")
            projection=make_automatic_reference(source,2026)
            self.assertEqual((projection["salary_income"],projection["limit"]),(target_income,0))
            self.assertIn("PRIOR_YEAR_CONDITIONS_CARRIED_FORWARD",projection["reason"])
            for mutation in ({"deductions_reference":950001},{"life_deduction_reference":10000},
                             {"life_deduction_reference":False},
                             {"social_insurance":1,"deductions_reference":950001}):
                suspect=dict(source,fields={**source["fields"], **mutation})
                with self.subTest(source=source_income,mutation=mutation):
                    result=make_automatic_reference(suspect,2026)
                    self.assertEqual(result["status"],"HOLD")
                    self.assertNotIn("limit",result)
        # No change to the existing input-complete or prior-year gate. A
        # source-tested 1-yen boundary is not a rounded-thousands comparison.
        outside=self.sample(2025,540001)
        valid=make_automatic_reference(outside,2026)
        self.assertEqual(valid.get("salary_income"),450001)
        self.assertEqual(evaluate_page(1,outside)["STATUS"],"HOLD")

    def test_confirmed_premiums_not_lost_and_large_income_unchanged(self):
        for yr in (2025,2026):
            x=self.sample(yr)
            x["fields"].update(life_new=5000, life_deduction_reference=5000)
            x["fields"]["deductions_reference"]+=5000
            self.assertEqual(evaluate_page(1,x)["REFERENCE_LIMIT"],0)
            self.assertEqual(make_automatic_reference(x,yr)["limit"],0)
        # Genuine declared source tax of zero + positive local levy is not
        # changed into 0 or withheld solely due to withholding itself.
        ordinary=evidence(2026,1740000,1000000,1040000,100000,0)
        self.assertEqual(evaluate_page(2,ordinary)["REFERENCE_LIMIT"],11000)
        self.assertEqual(make_automatic_reference(ordinary,2026)["limit"],11000)

    def test_actual_synthetic_pdfium_both_batch_paths_sibling_isolation(self):
        # Only the document bytes and Path.stat are supplied in memory.
        # Real extract, page classification, both numeric batch routes and
        # CSV writer execute; no real slips, Office or customer directories.
        fixture=fixture_module.NativePersonalReliefMarks(); fixture.setUpClass()
        shapes = [(1040000,0,None), (1040001,0,None), (1040000,10000,None),
                  (0,0,None), (1040000,0,"?"), (1040000,0,None)]
        with fixture.fitz.open() as doc:
            for g06,g27,g26 in shapes:
                p=doc.new_page(width=595.28,height=841.89)
                fixture._put(p,50,25,"令和８年分 給与所得の源泉徴収票",11)
                for i,(tag,val) in enumerate((("G04",840000),("G05",100000),("G06",g06),("G08",0),
                                              ("G26",g26),("G46",1040000),("G27",g27))):
                    fixture._put(p,50,50+25*i,tag,11,"helv")
                    if val is not None: fixture._put(p,110,50+25*i,str(val),11,"helv")
            for target in (None,2026):
                with self.subTest(target=target):
                    with fixture._contents(doc) as path:
                        rows=all_page_rows(path,target)
                    self.assertEqual([(x["STATUS"],x["REFERENCE_LIMIT"]) for x in rows],
                                     [("PROVISIONAL",0),("HOLD",""),("HOLD",""),
                                      ("HOLD",""),("HOLD",""),("PROVISIONAL",0)])
                    self.assertEqual(rows[1]["REASON"], "NATIONAL_DEDUCTIONS_SINGLE_ONLY"
                                     if target is None else "MORTGAGE_DEDUCTION_DETAIL_REVIEW")
                    self.assertEqual(rows[2]["REASON"], "LIFE_DEDUCTION_NOT_RECONCILED"
                                     if target is None else "MORTGAGE_LIFE_PREMIUM_REVIEW")
                    with TemporaryDirectory() as tmp:
                        out=Path(tmp)/"synthetic.tsv"
                        write_batch_bridge(rows,out)
                        with out.open(encoding="ascii") as src:
                            parsed=list(csv.DictReader(src,delimiter="\t"))
                        self.assertEqual([r["REFERENCE_LIMIT"] for r in parsed], ["0","","","","","0"])
                        self.assertEqual([r["PAGE"] for r in parsed], ["1","2","3","4","5","6"])


if __name__ == "__main__":
    unittest.main()
