import unittest
from research_kyoto_r9_levy_exemption import evaluate
from test_research_r8_personal_facts import facts

def personal(income, **kw):
    return facts(assessment_date="2027-01-01",aggregate_income=income,
                 marital_status="unmarried_other",children=[],**kw)

def levy(net,**kw):
    return dict(resident_year=2027,municipality="KyotoCity",municipality_reviewed=True,
                subject_key="a"*32,count_reviewed=True,same_livelihood_spouse_count=0,
                dependent_count=0,prior_total_income_after_loss=net,jan1_life_assistance=False,
                jan1_minor=False,jan1_disabled=False)|kw

def run(p,l):
    return evaluate(personal_exemption_facts=p,levy_facts=l)

class KyotoExemption(unittest.TestCase):
    def test_thresholds(self):
        for spouse in (0,1):
            for dependents in (0,1,2,3):
                n=spouse+dependents
                cap=450000 if n==0 else 350000*(n+1)+310000
                inc=450000 if n==0 else 350000*(n+1)+420000
                for aggregate in (cap-1,cap,cap+1,inc,inc+1):
                    for net in (aggregate,max(0,aggregate-1),0):
                        o=run(personal(aggregate),levy(net,same_livelihood_spouse_count=spouse,dependent_count=dependents))
                        self.assertIs(o["per_capita_statutory_non_taxable"],aggregate<=cap)
                        self.assertIs(o["income_levy_statutory_non_taxable"],net<=inc)
                        self.assertEqual(o["income_levy_threshold"],inc)
                        self.assertEqual(o["per_capita_threshold"],cap)
                        self.assertEqual(o["donation_limit"],"NOT_EVALUATED")

    def test_special_boundary_and_assistance(self):
        for amount in (1349999,1350000,1350001):
            for flag in ("jan1_minor","jan1_disabled","jan1_life_assistance"):
                o=run(personal(amount),levy(amount,**{flag:True}))
                self.assertIs(o["per_capita_statutory_non_taxable"],flag=="jan1_life_assistance" or amount<=1350000)
                self.assertIs(o["income_levy_statutory_non_taxable"],flag=="jan1_life_assistance" or amount<=1350000)
            p=personal(amount)|dict(marital_status="widowed_husband",female=True)
            o=run(p,levy(amount))
            self.assertIs(o["income_levy_statutory_non_taxable"],amount<=1350000)

    def test_unknown_does_not_hide_known_threshold(self):
        for amount in (450000,450001,1350000,1350001):
            o=run(personal(amount),levy(amount,jan1_minor=None))
            expected=True if amount<=450000 else None if amount<=1350000 else False
            self.assertIs(o["income_levy_statutory_non_taxable"],expected)
        o=run(personal(1500000),levy(0))
        self.assertFalse(o["per_capita_statutory_non_taxable"])
        self.assertTrue(o["income_levy_statutory_non_taxable"])

    def test_unapproved_inputs_hold(self):
        for f in (levy(450001),levy(0,subject_key="b"*32),levy(0,count_reviewed=False),
                  levy(0,municipality="Uji"),levy(0,dependent_count=True),levy(0,jan1_disabled=1),
                  levy(0,resident_year=2026)):
            self.assertTrue(run(personal(450000),f)["status"].startswith("HOLD_"))
        self.assertEqual(run(facts(),levy(0))["status"],"HOLD_PERSONAL_SCOPE")

if __name__=="__main__":
    unittest.main()
