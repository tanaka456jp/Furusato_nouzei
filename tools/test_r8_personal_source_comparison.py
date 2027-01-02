"""Synthetic, independent numeric expectations. No PDF, private record or Excel."""
import copy
import unittest

from audit_withholding_reconciliation import reconcile
from reconcile_salary_only_from_slip import compare_case, evaluate, REQUIRED_CONFIRMATIONS


def example(category="widow", income=1_350_000, relief_facts=None, **changes):
    # Restricted salary range has the published R8 740,000-yen subtraction.
    gross = income + 740_000 if income < 1_451_000 else 3_000_000
    family = {"spouse": "none", "general": 0, "special": 0, "elderly": 0,
              "cohabiting_elderly": 0, "under16": 0}
    source = {"salary_gross": gross, "salary_reference": income,
              "deductions_reference": 1_360_000, "income_tax_withheld": 0,
              "social_insurance": 50_000}
    relief = {"resident_year": 2027, "national_category": category,
              "resident_category": category, "exemption_date_category": category,
              "ordinary_resident_confirmed": True,
              "date_specific_eligibility_confirmed": True}
    if category == "single_parent":
        relief["qualifying_child_inventory"] = {"complete_inventory_match_confirmed":True,
            "deduction_date_bucket":"under16", "exemption_date_bucket":"under16"}
    relief.update(relief_facts or {})
    case = {"year": 2026, "confirmations": {k: True for k in REQUIRED_CONFIRMATIONS},
            "family": family, "source": source,
            "workbook": {"year": 2026, "resident_income_levy": 0, "donation_limit": 123000},
            "municipality": "standard", "r8_personal_relief": relief}
    for k, v in changes.items():
        case[k].update(v)
    return case


class R8PersonalReconciliationTests(unittest.TestCase):
    def test_09_widow_source_zero_personal_exemption_inclusive(self):
        for income in (1_349_999, 1_350_000):
            c = example(income=income)
            got = compare_case(c)
            self.assertEqual(got, {"status":"NOT_COMPARABLE",
                "reason":"R8_PERSONAL_EXEMPT_RESIDENT_LEVY_ONLY", "source_tax":"MATCH",
                "resident_income_levy":"MATCH_ZERO", "donation_limit":"NOT_VERIFIED"})
            for invalid in (1, 3_000):
                c["workbook"]["resident_income_levy"] = invalid
                self.assertEqual(compare_case(c)["status"], "MISMATCH")

    def test_first_yen_outside_special_exemption_can_have_positive_levy_but_no_source_tax(self):
        # R9 taxable basis (1,350,001 - 430,000 - 260,000 - 50,000)
        # = 610,001 => 610,000. 61,000 - 3,000 = 58,000.
        c = example(income=1_350_001,
                    relief_facts={"standard_rates_confirmed":True,"resident_adjustment_class":"widow"},
                    workbook={"resident_income_levy":58000})
        r = compare_case(c)
        self.assertEqual((r["source_tax"],r["resident_income_levy"],r["donation_limit"]),
                         ("MATCH","MATCH_POSITIVE","NOT_VERIFIED"))
        self.assertEqual(r["status"], "NOT_COMPARABLE")

    def test_10_single_parent_elderly_and_under16_ordinary_family_exemption(self):
        # One living dependent child + separately qualifying elderly relative.
        c = example("single_parent",1_400_000, family={"elderly":1, "under16":1},
                    source={"deductions_reference":1_920_000})
        # 1.4m > special 1.35m, but <= (350,000 * 3 + 420,000).
        self.assertEqual(compare_case(c)["reason"],"R8_PERSONAL_EXEMPT_RESIDENT_LEVY_ONLY")
        self.assertEqual(compare_case(c)["resident_income_levy"], "MATCH_ZERO")

    def test_elderly_relative_does_not_stand_in_for_omitted_under16_child(self):
        # Both national-source records agree at 0: an under-16 child gives
        # no ordinary national deduction. Only the verified family count
        # distinguishes a local threshold of 1.12m from 1.47m.
        case = example("single_parent",1_400_000, family={"elderly":1, "under16":0},
                       source={"deductions_reference":1_920_000},
                       relief_facts={"standard_rates_confirmed":True,
                                     "resident_adjustment_class":"single_parent_father"},
                       workbook={"resident_income_levy":16_000})
        self.assertEqual(reconcile(2026,case["source"])["source_tax"],"MATCH")
        for bad in (None,False,{},{"complete_inventory_match_confirmed":True,
                                    "deduction_date_bucket":"under16","exemption_date_bucket":"under16"}):
            c=copy.deepcopy(case)
            if bad is None: del c["r8_personal_relief"]["qualifying_child_inventory"]
            else: c["r8_personal_relief"]["qualifying_child_inventory"]=bad
            self.assertEqual(compare_case(c)["reason"],"R8_SINGLE_PARENT_CHILD_NOT_IN_VERIFIED_FAMILY")
        valid=copy.deepcopy(case);valid["family"]["under16"]=1
        self.assertEqual(compare_case(valid)["status"],"MISMATCH")  # still shows 16,000
        valid["workbook"]["resident_income_levy"]=0
        self.assertEqual(compare_case(valid)["resident_income_levy"],"MATCH_ZERO")
        self.assertEqual(reconcile(2026,valid["source"])["source_tax"],"MATCH")
        for key,value in (("complete_inventory_match_confirmed",False),("complete_inventory_match_confirmed",1),
                          ("deduction_date_bucket",[]),("exemption_date_bucket","elderly"),
                          ("deduction_date_bucket","cohabiting_elderly"),("extra",True)):
            c=copy.deepcopy(valid);c["r8_personal_relief"]["qualifying_child_inventory"][key]=value
            self.assertEqual(compare_case(c)["reason"],"R8_SINGLE_PARENT_CHILD_NOT_IN_VERIFIED_FAMILY")

    def test_10_positive_levy_with_elderly_and_child(self):
        # 410,000 taxable; gross 41,000 less adjustment 8,000 / 10,000.
        for sub, levy in (("single_parent_father",33000),("single_parent_mother",31000)):
            c = example("single_parent",2_020_000, family={"elderly":1,"under16":1},
                        relief_facts={"resident_adjustment_class":sub,"standard_rates_confirmed":True},
                        source={"deductions_reference":2_370_000,"social_insurance":500_000},
                        workbook={"resident_income_levy":levy})
            self.assertEqual(compare_case(c)["resident_income_levy"],"MATCH_POSITIVE")
            c["workbook"]["resident_income_levy"] = 31000 if levy == 33000 else 33000
            self.assertEqual(compare_case(c)["status"],"MISMATCH")

    def test_11_under16_and_confirmed_gross_social_amount_not_additive(self):
        # Source social 700k is the total INCLUDING a privately confirmed
        # sub-amount (e.g. 40k); the comparison must NOT add that again.
        # PDF extraction and validation of this breakdown are separate.
        for sub, levy in (("single_parent_father",56000),("single_parent_mother",54000)):
            c = example("single_parent",2_020_000, family={"under16":1},
                        relief_facts={"resident_adjustment_class":sub,"standard_rates_confirmed":True},
                        source={"deductions_reference":2_090_000,"social_insurance":700_000},
                        workbook={"resident_income_levy":levy})
            self.assertEqual(compare_case(c)["resident_income_levy"],"MATCH_POSITIVE")
            c["source"]["social_insurance"] += 40_000
            self.assertEqual(compare_case(c)["reason"],
                             "SOURCE_DEDUCTIONS_INCLUDE_UNMODELLED_CREDITS_OR_DEDUCTIONS")

    def test_positive_rounded_taxable_basis_can_produce_a_zero_levy(self):
        # Income > special/ordinary thresholds. Base = 1,000 or 3,000.
        # Separate city/prefecture 100-yen floors on the remaining tax
        # (50 / 150 yen) give 0 / 0 for standard (60:40), and 0 / 100
        # for designated (80:20); no donation ceiling is verified.
        for city, gross_taxable, expected in (("standard",1000,0),("designated",1000,0),
                                              ("standard",3000,0),("designated",3000,100)):
            social = 2_020_000 - 430_000 - 260_000 - gross_taxable
            c = example(income=2_020_000,
                        source={"social_insurance":social,
                                "deductions_reference":1_310_000+social},
                        relief_facts={"standard_rates_confirmed": True, "resident_adjustment_class":"widow"},
                        workbook={"resident_income_levy":expected})
            c["municipality"] = city
            result=compare_case(c)
            self.assertEqual(result["reason"], "R8_PERSONAL_CALCULATED_RESIDENT_LEVY_ONLY")
            self.assertEqual(result["resident_income_levy"],"MATCH_ZERO" if not expected else "MATCH_POSITIVE")

    def test_exemption_never_skips_source_comparison_or_approves_donation(self):
        c = example()
        for field in ("income_tax_withheld","deductions_reference","salary_reference"):
            d = copy.deepcopy(c)
            d["source"][field] += 1
            result = compare_case(d)
            self.assertEqual(result["status"], "NOT_COMPARABLE")
            self.assertNotIn("resident_income_levy", result)
        for limit in (0,1,1000,999999):
            d = copy.deepcopy(c)
            d["workbook"]["donation_limit"] = limit
            self.assertEqual(compare_case(d)["donation_limit"],"NOT_VERIFIED")
            self.assertEqual(evaluate([d],min_cases=1)["release_decision"],"HOLD")

    def test_optional_record_rejects_unconfirmed_inputs(self):
        c = example()
        for field, val in [
            ("ordinary_resident_confirmed",1),("date_specific_eligibility_confirmed",False),
            ("national_category",[]),("national_category","none"),("resident_category",None),
            ("exemption_date_category","single_parent"),("resident_year",2026),
            ("resident_year",True),("resident_year","2027"),("unexpected",1)]:
            d = copy.deepcopy(c)
            d["r8_personal_relief"][field]=val
            result = compare_case(d)
            self.assertNotIn("resident_income_levy", result)
            self.assertEqual(result["status"],"NOT_COMPARABLE")
        for k in c["r8_personal_relief"]:
            d=copy.deepcopy(c); del d["r8_personal_relief"][k]
            self.assertNotIn("resident_income_levy", compare_case(d))
        for section,field,val in [("workbook","year",2025),("family","spouse","ordinary"),
                                   ("confirmations","no_other_income",False)]:
            d=copy.deepcopy(c);d[section][field]=val
            self.assertNotIn("resident_income_levy", compare_case(d))
        for y in [2025,2027]:
            d=copy.deepcopy(c);d["year"]=y;d["workbook"]["year"]=y
            self.assertNotIn("resident_income_levy", compare_case(d))
        d=copy.deepcopy(c);d["municipality"]="unverified"
        self.assertNotIn("resident_income_levy", compare_case(d))

    def test_contradictory_optional_evidence_and_missing_child_do_not_compare(self):
        for facts in ({"resident_adjustment_class":"single_parent_mother"},
                      {"standard_rates_confirmed":1}):
            self.assertNotIn("resident_income_levy",compare_case(example(relief_facts=facts)))
        case = example("single_parent",source={"deductions_reference":1_440_000})
        self.assertEqual(compare_case(case)["reason"], "R8_SINGLE_PARENT_CHILD_NOT_IN_VERIFIED_FAMILY")

    def test_nonexempt_requires_adjustment_class_and_verified_standard_rates(self):
        c=example(income=1_350_001)
        for facts in ({},{"standard_rates_confirmed":1,"resident_adjustment_class":"widow"},
                      {"standard_rates_confirmed": True, "resident_adjustment_class":"single_parent_father"}):
            d=copy.deepcopy(c);d["r8_personal_relief"].update(facts)
            self.assertEqual(compare_case(d)["reason"], "R8_RESIDENT_RATES_OR_ADJUSTMENT_CLASS_UNCONFIRMED")

    def test_withholding_zero_is_not_housing_credit_evidence_at_1000_taxable(self):
        for delta in (-1,0,1,2,500,998,999,1000,1001,1999,2000):
            f={"salary_reference": 1_800_000,"deductions_reference":1_800_000-delta,
               "income_tax_withheld":0,"mortgage_possible_credit":2000}
            for year in (2025,2026):
                r=reconcile(year,f)
                self.assertEqual(r["source_tax"],"MATCH" if delta<1000 else "NOT_COMPARABLE")
                self.assertEqual(r["donation_limit"],"NOT_VERIFIED")
                if delta>=1000: self.assertEqual(r["reason"],"HOUSING_APPLIED_CREDIT_MISSING")
            if delta<1000:
                self.assertEqual(reconcile(2026,dict(f,income_tax_withheld=100))["source_tax"],"NOT_COMPARABLE")
                self.assertEqual(reconcile(2026,dict(f,mortgage_credit=1))["reason"],"INVALID_HOUSING_CREDIT")
        self.assertEqual(reconcile("2026",f)["reason"],"UNAPPROVED_YEAR")
