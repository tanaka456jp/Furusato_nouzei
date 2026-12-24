"""Synthetic strict typed-source / same-row reviewed facts and cap reference tests."""
import copy
import json
import subprocess
import sys
from pathlib import Path
import unittest
from test_research_r8_personal_salary_check import fixture
from review_personal_salary_source import (
    pin_source, reviewed_reference, SOURCE_SCHEMA, REVIEW_SCHEMA,
)

def pair(**kw):
    case=fixture(**kw)
    typed=case.pop("source")
    raw={k:v for k,v in typed.items() if k not in ("source_year","subject_key")}
    source=dict(schema=SOURCE_SCHEMA,subject_key=typed["subject_key"],
                raw=dict(schema="furusato-withholding/v1",year=2026,fields=raw))
    review=dict(schema=REVIEW_SCHEMA,source_sha256=pin_source(source),**case)
    return source,review

class SourceReview(unittest.TestCase):
    def hold(self,source,review,reason=None):
        before=copy.deepcopy((source,review))
        got=reviewed_reference(source,review)
        self.assertEqual(got["status"],"HOLD",got)
        self.assertEqual(got["authority"],"NONE")
        self.assertNotIn("special_credit_boundary_reference",got)
        for key in ("donation_limit","filing_limit","one_stop_limit"):
            self.assertEqual(got[key],"NOT_EVALUATED")
        if reason:self.assertEqual(got["reason"],reason)
        self.assertEqual((source,review),before)
    def test_zero_source_not_zero_resident(self):
        for category,role,expected,limit in (
                ("single_parent","mother",48000,12000),
                ("single_parent","father",50000,13000),
                ("widow","mother",54000,14000)):
            with self.subTest(category=category,role=role):
                src,review=pair(category=category,role=role)
                before=copy.deepcopy((src,review))
                out=reviewed_reference(src,review)
                self.assertEqual(out["status"],"REFERENCE_SPECIAL_CAP_ONLY",out)
                self.assertEqual(out["year_end_tax"],0)
                self.assertEqual(out["resident_income_levy"],expected)
                self.assertEqual(out["special_credit_boundary_reference"],limit)
                self.assertEqual(out["donation_limit"],"NOT_EVALUATED")
                self.assertEqual(out["filing_limit"],"NOT_EVALUATED")
                self.assertEqual(out["one_stop_limit"],"NOT_EVALUATED")
                self.assertEqual((src,review),before)
    def test_actual_exemption(self):
        src,review=pair(gross=2090000)
        out=reviewed_reference(src,review)
        self.assertEqual(out["status"],"REFERENCE_NO_INCOME_LEVY")
        self.assertTrue(out["statutory_income_levy_non_taxable"])
        self.assertEqual(out["special_credit_boundary_reference"],0)
        src,review=pair(gross=2090000,jan1_married=True)
        self.assertGreater(reviewed_reference(src,review)["resident_income_levy"],0)
    def test_source_pin_changes_no_implicit_confirmation(self):
        for k in ("salary_gross","salary_reference","deductions_reference","income_tax_withheld","social_insurance","basic_reference","under16_count","income_adjustment"):
            src,review=pair()
            src["raw"]["fields"][k]+=1
            self.hold(src,review,"SOURCE_REVIEW_PIN_MISMATCH")
        src,review=pair()
        src["subject_key"]="b"*32
        self.hold(src,review,"SOURCE_REVIEW_PIN_MISMATCH")
        review["source_sha256"]=pin_source(src)
        self.hold(src,review,"SUBJECT_MISMATCH")
    def test_fatal_raw_shapes(self):
        for k in ("salary_gross","salary_reference","deductions_reference","income_tax_withheld","social_insurance","basic_reference","under16_count","income_adjustment"):
            for v in (True,1.0,"1",None,-1,10**12+1):
                src,review=pair()
                src["raw"]["fields"][k]=v
                self.hold(src,review)
            src,review=pair()
            del src["raw"]["fields"][k]
            self.hold(src,review,"SOURCE_SCOPE")
        for extra in ("mortgage_credit","life_new","dependent_general_count","personal_name","source_g26_inner"):
            src,review=pair();src["raw"]["fields"][extra]=0
            self.hold(src,review,"SOURCE_SCOPE")
        for bad in (2026.0,True,"2026",2025):
            src,review=pair();src["raw"]["year"]=bad
            self.hold(src,review)
    def test_reviews_and_recomputed_mismatches(self):
        for fact in ("national","resident","exemption","levy_facts"):
            src,review=pair();review[fact]["subject_key"]="b"*32
            self.hold(src,review)
        for k in ("salary_reference","deductions_reference","income_tax_withheld","basic_reference","income_adjustment"):
            src,review=pair();src["raw"]["fields"][k]+=1
            review["source_sha256"]=pin_source(src)
            self.hold(src,review)
        for k in ("same_subject_source_reviewed","all_deductions_reviewed_no_others","no_other_credits_or_local_reductions"):
            src,review=pair();review["reviewed_checks"][k]=1
            self.hold(src,review,"CONFIRMATION_REQUIRED")
        src,review=pair();review["unknown"]=True
        self.hold(src,review,"SOURCE_REVIEW_PIN_MISMATCH")
    def test_detached_source_and_review_on_crosscheck(self):
        from unittest.mock import patch
        import review_personal_salary_source as mod
        src,review=pair()
        expected=reviewed_reference(src,review)
        real=mod.check
        def mutate_external_after_check(**kwargs):
            ans=real(**kwargs)
            src["raw"]["fields"]["basic_reference"]=0
            review["resident"]["reviewed_parent_role"]="father"
            return ans
        with patch.object(mod,"check",side_effect=mutate_external_after_check):
            self.assertEqual(reviewed_reference(src,review),expected)
        self.assertNotEqual(src["raw"]["fields"]["basic_reference"],1040000)
        for bad in (float("nan"),object(),{"x":object()}):
            src,review=pair();review["bad"]=bad
            invalid=reviewed_reference(src,review)
            self.assertEqual(invalid["reason"],"REVIEW_INPUT_INVALID")
            self.assertNotIn("special_credit_boundary_reference",invalid)
            self.assertIs(review["bad"],bad)
        src,review=pair();review["cycle"]=review
        out=reviewed_reference(src,review)
        self.assertEqual(out["status"],"HOLD")
        self.assertNotIn("special_credit_boundary_reference",out)
    def test_cli_duplicate_key_and_success(self):
        file=Path(__file__).with_name("review_personal_salary_source.py")
        src,review=pair()
        valid=subprocess.run([sys.executable,str(file)],input=json.dumps(dict(source=src,review=review)).encode(),
                             capture_output=True,check=False)
        self.assertEqual(valid.returncode,0)
        out=json.loads(valid.stdout)
        self.assertEqual(out["special_credit_boundary_reference"],12000)
        self.assertNotIn(src["subject_key"],valid.stdout.decode())
        self.assertNotIn(review["source_sha256"],valid.stdout.decode())
        duplicate=subprocess.run([sys.executable,str(file)],input=b'{"source":{},"source":{},"review":{}}',
                                 capture_output=True,check=False)
        self.assertEqual(duplicate.returncode,2)
        self.assertEqual(json.loads(duplicate.stdout)["reason"],"REVIEW_INPUT_INVALID")
