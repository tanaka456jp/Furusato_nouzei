import copy
import unittest
from research_r8_personal_facts import assess_category, relief_from_reviewed_facts

def child(**changes):
    return dict(is_child=True, same_livelihood=True, aggregate_after_loss=620000,
                claimed_elsewhere=False, **{}) | changes

def facts(**changes):
    return dict(assessment_date="2026-12-31", ordinary_resident=True, facts_reviewed=True,
                aggregate_income=5000000, marital_status="unmarried_other", female=False,
                deemed_marriage=False, has_confirmed_dependent=False,
                children_complete=True, children=[child()],subject_key="a"*32,reviewed_parent_role=None) | changes

def evaluate(f, scope="national_deduction"):
    return assess_category(scope=scope, facts=f)

class PersonalFactsTest(unittest.TestCase):
    def assertCategory(self, f, expected, scope="national_deduction"):
        r = evaluate(f, scope)
        self.assertEqual(r["category"], expected)
        self.assertEqual(r["status"],"REFERENCE_CLASSIFIED" if expected is not None else "HOLD_FACTS_INCOMPLETE")
        self.assertEqual(r["authority"], "NONE")
        self.assertEqual(r["donation_limit"], "NOT_EVALUATED")

    def test_r8_child_and_own_income_boundaries(self):
        for scope in ("national_deduction","resident_deduction","resident_exemption"):
            date = "2027-01-01" if scope == "resident_exemption" else "2026-12-31"
            for own in (4999999,5000000,5000001):
                for ci in (579999,580000,580001,619999,620000,620001):
                    self.assertCategory(facts(assessment_date=date,aggregate_income=own,
                                             children=[child(aggregate_after_loss=ci)]),
                                        "single_parent" if own<=5000000 and ci<=620000 else "none", scope)

    def test_widow_priority_and_history(self):
        for m in ("unmarried_other","divorced_husband","widowed_husband","married"):
            for female in (False,True):
                for dependent in (False,True):
                    for c in ([],[child()]):
                        if m=="married": expected="none"
                        elif c: expected="single_parent"
                        elif female and (m=="widowed_husband" or (m=="divorced_husband" and dependent)): expected="widow"
                        else: expected="none"
                        self.assertCategory(facts(marital_status=m,female=female,has_confirmed_dependent=dependent,children=c),expected)

    def test_all_child_prerequisites_and_not_another_claim(self):
        for is_child in (True,False,None):
            for same in (True,False,None):
                for other in (True,False,None):
                    f=facts(children=[child(is_child=is_child,same_livelihood=same,claimed_elsewhere=other)])
                    if is_child is False or same is False or other is True: expected="none"
                    elif is_child is True and same is True and other is False: expected="single_parent"
                    else: expected=None
                    self.assertCategory(f,expected)

    def test_roster_missing_is_not_absence_and_any_known_child_wins(self):
        self.assertCategory(facts(children_complete=False,children=[]),None)
        self.assertCategory(facts(children_complete=False,children=[child(aggregate_after_loss=620001)]),None)
        self.assertCategory(facts(children_complete=False,children=[child(),child(aggregate_after_loss=None)]),"single_parent")
        self.assertCategory(facts(children_complete=True,children=[]),"none")
        self.assertCategory(facts(marital_status="widowed_husband", female=True,
                                 children_complete=False,children=[]),None)
        self.assertCategory(facts(marital_status="widowed_husband",female=True,
                                 children_complete=True,children=[child(aggregate_after_loss=None)]),None)

    def test_de_facto_and_unknown(self):
        self.assertCategory(facts(deemed_marriage=True),"none")
        self.assertCategory(facts(marital_status="widowed_husband",female=True,deemed_marriage=True,children=[]),"none")
        self.assertCategory(facts(deemed_marriage=None),None)
        self.assertCategory(facts(deemed_marriage=None, aggregate_income=5000001),"none")
        self.assertCategory(facts(aggregate_income=None),None)
        self.assertCategory(facts(marital_status=None),None)
        self.assertCategory(facts(marital_status="divorced_husband",female=True,children=[],has_confirmed_dependent=None),None)

    def test_invalid_facts_hold_no_output(self):
        for bad in (False, 0.0, "0", -1, [], {}):
            for f in (facts(aggregate_income=bad),facts(children=[child(aggregate_after_loss=bad)])):
                self.assertEqual(evaluate(f)["status"],"HOLD_INPUT")
        for bad in (0,1,"true",[],{}):
            for name in ("female","deemed_marriage","has_confirmed_dependent","children_complete"):
                self.assertEqual(evaluate(facts(**{name:bad}))["status"],"HOLD_INPUT")
        for f in (facts(children=[{}]),facts(children=[child(x=1)]),facts(children=[child()]*101),facts(extra=True)):
            self.assertEqual(evaluate(f)["status"],"HOLD_INPUT")
        for f in (facts(ordinary_resident=1),facts(facts_reviewed=False),facts(ordinary_resident=None)):
            self.assertEqual(evaluate(f)["status"],"HOLD_UNREVIEWED")
        self.assertEqual(evaluate(facts(marital_status="missing_spouse"))["status"],"HOLD_EXCEPTIONAL_MARITAL_STATUS")

    def test_date_exact_and_no_mutation(self):
        f=facts()
        before=copy.deepcopy(f)
        self.assertEqual(evaluate(f)["status"],"REFERENCE_CLASSIFIED")
        self.assertEqual(f,before)
        self.assertEqual(evaluate(f,"resident_exemption")["status"],"HOLD_DATE")
        self.assertEqual(evaluate(facts(assessment_date="2027-01-01"),"resident_deduction")["status"],"HOLD_DATE")
        self.assertEqual(evaluate(facts(),"unknown")["status"],"HOLD_SCOPE")

    def test_resident_exemption_date_not_deduction_date(self):
        for i in (1349999,1350000,1350001):
            national=facts(aggregate_income=i,reviewed_parent_role="father")
            resident=facts(aggregate_income=i,reviewed_parent_role="father")
            exemption=facts(assessment_date="2027-01-01",aggregate_income=i)
            rr=relief_from_reviewed_facts(national=national,resident=resident,exemption=exemption)
            self.assertEqual(rr["amounts"]["national_deduction"],350000)
            self.assertEqual(rr["amounts"]["resident_deduction"],300000)
            self.assertEqual(rr["amounts"]["resident_personal_difference"],10000)
            self.assertIs(rr["amounts"]["special_resident_exemption"],i<=1350000)
            e=exemption|dict(marital_status="married")
            rr=relief_from_reviewed_facts(national=national,resident=resident,exemption=e)
            self.assertFalse(rr["amounts"]["special_resident_exemption"])
            self.assertEqual(rr["amounts"]["resident_deduction"],300000)
            self.assertEqual(rr["amounts"]["resident_personal_difference"],10000)
            self.assertEqual(rr["amounts"]["ordinary_levy_and_donation_limit"],"NOT_EVALUATED")

    def test_combined_widow_amount_and_unknown(self):
        n=facts(aggregate_income=1000000, marital_status="widowed_husband",female=True,children=[])
        r=n|dict(aggregate_income=1200000)
        e=r|dict(assessment_date="2027-01-01",deemed_marriage=None)
        out=relief_from_reviewed_facts(national=n,resident=r,exemption=e)
        self.assertEqual(out["status"],"HOLD_FACTS_INCOMPLETE")
        self.assertEqual(out["amounts"]["national_deduction"],270000)
        self.assertEqual(out["amounts"]["resident_deduction"],260000)
        self.assertEqual(out["amounts"]["resident_personal_difference"],10000)
        self.assertIsNone(out["amounts"]["special_resident_exemption"])
        for bad in (e|dict(aggregate_income=1200001),e|dict(aggregate_income=None)):
            self.assertEqual(relief_from_reviewed_facts(national=n,resident=r,exemption=bad)["status"],"HOLD_INCOME_BASIS")

    def test_same_subject_and_known_same_date_conflict(self):
        n=facts(aggregate_income=2000000,reviewed_parent_role="father")
        r=n.copy()
        e=r|dict(assessment_date="2027-01-01")
        self.assertEqual(relief_from_reviewed_facts(national=n,
            resident=r|dict(subject_key="b"*32),exemption=e)["status"],"HOLD_SUBJECT_MISMATCH")
        for key,value in (("marital_status","married"),("female",True),("deemed_marriage",True),
                          ("reviewed_parent_role","mother")):
            out=relief_from_reviewed_facts(national=n,resident=r|{key:value},exemption=e)
            self.assertEqual(out["status"],"HOLD_SAME_DATE_FACT_CONFLICT")
            self.assertNotIn("amounts",out)
        for role, expected in (("father",10000),("mother",50000),(None,None)):
            n2=n|dict(reviewed_parent_role=role)
            r2=r|dict(reviewed_parent_role=role)
            out=relief_from_reviewed_facts(national=n2,resident=r2,exemption=e)
            self.assertEqual(out["amounts"]["resident_personal_difference"],expected)
            self.assertEqual(out["status"],"REFERENCE_CLASSIFIED" if role is not None else "HOLD_FACTS_INCOMPLETE")
        for key in ("subject_key","reviewed_parent_role"):
            self.assertEqual(evaluate(facts(**{key: []}))["status"],"HOLD_INPUT")

if __name__=="__main__":
    unittest.main()
