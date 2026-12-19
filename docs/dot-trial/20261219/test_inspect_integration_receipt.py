import json
import tempfile
import unittest
from pathlib import Path
from inspect_integration_receipt import FIXED, MATCH, STEP, inspect, parse


class IntegrationReceiptTest(unittest.TestCase):
    def setUp(self):
        self.e = {"source_head":"a"*40, "workbook_sha256":"b"*64, "run_id":"1234567", "run_attempt":"2",
                  "job_id":155029962784, "job_status":"completed", "job_conclusion":"success",
                  "observed_steps":[{"name":STEP,"status":"completed","conclusion":"success"}]}
        self.r = FIXED | {k:self.e[k] for k in MATCH} | {"elapsed_seconds":9.75}

    def test_match_is_synthetic_only_and_remains_release_hold(self):
        out = inspect(self.e, self.r)
        self.assertEqual(out["reason"], "SYNTHETIC_RECEIPT_MATCH_ONLY")
        self.assertEqual(out["release"], "HOLD")
        self.assertEqual(out["gate"], "HOLD")
        self.assertEqual(out["artifact_authenticity"], "NOT_VERIFIED")

    def test_old_attempt_wrong_head_and_changed_file_cannot_match(self):
        for key,value in (("run_attempt","1"),("source_head","f"*40),("workbook_sha256","c"*64)):
            with self.subTest(key=key):
                self.assertEqual(inspect(self.e,self.r | {key:value})["reason"], "RECEIPT_IDENTITY_MISMATCH")

    def test_observed_failed_or_skipped_step_trumps_claim(self):
        for outcome in ("failure","skipped","cancelled"):
            with self.subTest(outcome=outcome):
                self.e["observed_steps"][0]["conclusion"] = outcome
                self.assertEqual(inspect(self.e,self.r)["reason"], "OBSERVED_STEP_NOT_SUCCESSFUL")

    def test_step_success_cannot_override_failed_or_running_job(self):
        for verdict in ("failure", "cancelled", None):
            with self.subTest(verdict=verdict):
                changed = self.e | {"job_conclusion": verdict}
                self.assertEqual(inspect(changed, self.r)["reason"], "OBSERVED_JOB_NOT_SUCCESSFUL")
        changed = self.e | {"job_status": "in_progress"}
        self.assertEqual(inspect(changed, self.r)["reason"], "OBSERVED_JOB_NOT_COMPLETED")

    def test_earlier_step_receipt_does_not_turn_job_failure_into_pass(self):
        evidence = self.e | {"job_conclusion": "failure"}
        result = inspect(evidence, self.r)
        self.assertEqual(result["reason"], "OBSERVED_JOB_NOT_SUCCESSFUL")
        self.assertEqual(result["earlier_step_receipt"], "SYNTHETIC_FIELDS_MATCH_ONLY")
        self.assertEqual(result["gate"], "HOLD")
        self.assertEqual(result["release"], "HOLD")
        self.assertEqual(result["artifact_authenticity"], "NOT_VERIFIED")

    def test_failed_job_earlier_step_needs_matching_receipt(self):
        evidence = self.e | {"job_conclusion":"failure"}
        for receipt in (None, self.r | {"run_attempt":"1"}, self.r | {"reader_exe_executed":True}):
            self.assertNotIn("earlier_step_receipt", inspect(evidence, receipt))
        self.assertNotIn("earlier_step_receipt", inspect(evidence | {"workbook_sha256":None}, self.r))

    def test_cancelled_job_and_failed_step_do_not_get_earlier_receipt_status(self):
        self.assertNotIn("earlier_step_receipt", inspect(self.e | {"job_conclusion":"cancelled"}, self.r))
        self.e["observed_steps"][0]["conclusion"]="failure"
        self.assertNotIn("earlier_step_receipt", inspect(self.e | {"job_conclusion":"failure"}, self.r))

    def test_missing_job_identity_cannot_match(self):
        for value in (None, True, "155029962784", -1):
            with self.subTest(value=value):
                self.assertEqual(inspect(self.e | {"job_id": value}, self.r)["reason"],
                                 "INVALID_OBSERVED_JOB_IDENTITY")

    def test_stale_step_success_without_completed_state_does_not_match(self):
        for status in (None, "queued", "in_progress"):
            with self.subTest(status=status):
                e = self.e | {"observed_steps": [{"name": STEP, "status": status, "conclusion": "success"}]}
                self.assertEqual(inspect(e, self.r)["reason"], "STEP_NOT_TERMINAL")

    def test_success_without_receipt_or_independent_hash_is_not_match(self):
        self.assertEqual(inspect(self.e)["reason"], "MISSING_RECEIPT")
        self.e.pop("workbook_sha256")
        self.assertEqual(inspect(self.e,self.r)["reason"], "EXPECTED_WORKBOOK_HASH_UNVERIFIED")

    def test_duplicate_step_is_ambiguous(self):
        self.e["observed_steps"] *= 2
        self.assertEqual(inspect(self.e,self.r)["reason"], "MISSING_OR_AMBIGUOUS_STEP")

    def test_reader_macro_scope_and_boolean_types_are_strict(self):
        for key,value in (("reader_exe_executed",True),("synthetic_only",1),("macros_enabled",True)):
            self.assertEqual(inspect(self.e,self.r | {key:value})["reason"], "RECEIPT_SCOPE_MISMATCH")

    def test_duration_is_not_boolean_or_nonfinite(self):
        for value in (True, float("inf"), -1):
            self.assertEqual(inspect(self.e,self.r | {"elapsed_seconds":value})["reason"], "INVALID_RECEIPT_DURATION")

    def test_bom_supported_without_accepting_duplicate_json_keys(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/"receipt.json"
            path.write_text(json.dumps(self.r), encoding="utf-8-sig")
            self.assertEqual(parse(path), self.r)
            path.write_text('{"run_attempt":"1","run_attempt":"2"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError,"duplicate"):
                parse(path)


if __name__=="__main__":
    unittest.main(verbosity=2)
