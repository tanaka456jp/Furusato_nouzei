import unittest
from research_r8_personal_salary_check import check, CHECKS
from test_research_r8_personal_facts import facts, child
from test_research_kyoto_r9_levy_exemption import levy

def fixture(*, gross=2180000,social=180000,category="single_parent",role="mother",jan1_married=False):
    # Hand-calculated low-salary table in this fixture only.
    income=max(0,gross-740000)
    dependent=int(category=="single_parent")
    deduction=dict(single_parent=350000,widow=270000,none=0)[category]
    n=facts(aggregate_income=income,marital_status="widowed_husband" if category=="widow" else "unmarried_other",
            female=category=="widow" or role=="mother",children=[child()] if dependent else [],
            has_confirmed_dependent=bool(dependent),
            reviewed_parent_role=role if dependent else None)
    e=n|dict(assessment_date="2027-01-01")
    if jan1_married: e=e|dict(marital_status="married")
    d=1040000+social+deduction
    # Marginal first bracket only for fixtures below 2.2m gross.
    principal=max(0,income-d)//1000*50
    source=dict(subject_key="a"*32,source_year=2026,salary_gross=gross,salary_reference=income,
        deductions_reference=d,income_tax_withheld=principal*1021//100000*100,social_insurance=social,
        basic_reference=1040000,under16_count=dependent,income_adjustment=0)
    return dict(source=source,reviewed_checks=dict.fromkeys(CHECKS,True),national=n,resident=n.copy(),
                exemption=e,levy_facts=levy(income,dependent_count=dependent))

class SalaryPersonalCrosscheck(unittest.TestCase):
    def test_zero_source_nonzero_resident(self):
        # R8 gross 2.18m -> income 1.44m; national deductions 1.57m,
        # resident deductions .91m, taxable .53m, 5k adjustment for mother.
        a=check(**fixture())
        self.assertEqual(a["status"],"REFERENCE_CROSSCHECK_ONLY")
        self.assertEqual(a["year_end_tax"],0)
        self.assertEqual(a["resident_taxable"],530000)
        self.assertEqual(a["resident_income_levy_parts"],(38400,9600))
        self.assertEqual(a["resident_income_levy"],48000)
        self.assertEqual(a["donation_limit"],"NOT_EVALUATED")
        b=check(**fixture(role="father"))
        self.assertEqual(b["resident_income_levy_parts"],(40000,10000))

    def test_special_non_tax_boundary(self):
        # 2.09m - .74m = 1.35m; statutory personal non-taxability still applies.
        a=check(**fixture(gross=2090000))
        self.assertEqual(a["resident_income_levy"],0)
        self.assertTrue(a["statutory_income_levy_non_taxable"])
        b=check(**fixture(gross=2090001))
        self.assertFalse(b["statutory_income_levy_non_taxable"])
        self.assertGreater(b["resident_income_levy"],0)
        # January 1 remarriage differs from December 31: no special personal exemption.
        c=check(**fixture(gross=2090000,jan1_married=True))
        self.assertFalse(c["statutory_income_levy_non_taxable"])
        self.assertGreater(c["resident_income_levy"],0)

    def test_widow_zero_source_and_local_positive(self):
        a=check(**fixture(category="widow"))
        self.assertEqual(a["status"],"REFERENCE_CROSSCHECK_ONLY")
        self.assertEqual(a["year_end_tax"],0)
        self.assertEqual(a["resident_income_levy_parts"],(43200,10800))

    def test_source_and_subject_mismatch_rejected(self):
        for key,value,reason in (("salary_reference",1440001,"G05_SALARY_REFERENCE_MISMATCH"),
             ("deductions_reference",1570001,"G06_DEDUCTIONS_MISMATCH"),
             ("basic_reference",1040001,"G46_BASIC_MISMATCH"),
             ("income_tax_withheld",100,"G08_SOURCE_TAX_MISMATCH"),
             ("subject_key","b"*32,"SUBJECT_MISMATCH"),("income_adjustment",1,"SOURCE_SCOPE")):
            k=fixture()
            k["source"][key]=value
            r=check(**k)
            self.assertEqual(r["reason"],reason)
            self.assertNotIn("resident_income_levy",r)
        for scope in ("national","resident"):
            for flag in (False,None):
                k=fixture()
                k[scope]=k[scope]|dict(has_confirmed_dependent=flag)
                self.assertEqual(check(**k)["reason"],"PERSONAL_FAMILY_SCOPE")
        k=fixture(category="widow")
        k["resident"]=k["resident"]|dict(has_confirmed_dependent=True)
        self.assertEqual(check(**k)["reason"],"PERSONAL_FAMILY_SCOPE")
        k=fixture()
        k["reviewed_checks"]["same_subject_source_reviewed"]=1
        self.assertEqual(check(**k)["reason"],"CONFIRMATION_REQUIRED")

if __name__=="__main__":
    unittest.main()
