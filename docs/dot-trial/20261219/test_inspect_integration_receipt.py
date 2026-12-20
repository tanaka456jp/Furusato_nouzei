import json
import tempfile
import subprocess
import sys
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

    def pretest_witness(self):
        return {"schema":"furusato-integrated-pretest-identity/v1","phase":"BEFORE_PARITY",
                "workbook_role":"INTEGRATED_REVIEW_ONLY","source_head":self.e["source_head"],
                "run_id":self.e["run_id"],"run_attempt":self.e["run_attempt"],
                "job_id":self.e["job_id"],"workbook_sha256":self.e["workbook_sha256"]}

    def test_separate_pretest_fills_missing_digest_without_granting_authority(self):
        evidence = self.e | {"workbook_sha256":None}
        out = inspect(evidence,self.r,self.pretest_witness())
        self.assertEqual(out["reason"],"SYNTHETIC_RECEIPT_MATCH_ONLY")
        self.assertEqual(out["pretest_identity"],"FIELDS_MATCH_ONLY")
        self.assertEqual((out["gate"],out["release"],out["artifact_authenticity"]),("HOLD","HOLD","NOT_VERIFIED"))
        self.assertIsNone(evidence["workbook_sha256"])

    def test_new_candidate_cannot_match_without_an_independent_pretest_input(self):
        # The later job/receipt hash is not a substitute for the separate input.
        out = inspect(self.e, self.r, require_pretest=True)
        self.assertEqual(out["reason"], "REQUIRED_PRETEST_NOT_PROVIDED")
        self.assertEqual(out["pretest_identity"], "NOT_OBSERVED")
        self.assertEqual((out["gate"], out["release"], out["artifact_authenticity"]),
                         ("HOLD", "HOLD", "NOT_VERIFIED"))
        self.assertNotIn("receipt_scope", out)
        self.assertEqual(inspect(self.e, self.r)["reason"], "SYNTHETIC_RECEIPT_MATCH_ONLY")

    def test_new_candidate_exact_witness_matches_fields_only(self):
        out = inspect(self.e, self.r, self.pretest_witness(), require_pretest=True)
        self.assertEqual(out["reason"], "SYNTHETIC_RECEIPT_MATCH_ONLY")
        self.assertEqual(out["pretest_identity"], "FIELDS_MATCH_ONLY")
        self.assertEqual(out["artifact_authenticity"], "NOT_VERIFIED")
        self.assertEqual(out["release"], "HOLD")
        corrupt = self.pretest_witness() | {"workbook_sha256": "c"*64}
        self.assertEqual(inspect(self.e, self.r, corrupt, require_pretest=True)["reason"],
                         "PRETEST_DIGEST_CONFLICT")
        self.assertEqual(inspect(self.e, self.r, None, require_pretest=True)["reason"],
                         "INVALID_PRETEST_IDENTITY")

    def test_new_candidate_historical_failure_is_not_masked_by_missing_witness(self):
        self.e["observed_steps"][0]["conclusion"] = "failure"
        out = inspect(self.e, self.r, require_pretest=True)
        self.assertEqual(out["reason"], "OBSERVED_STEP_NOT_SUCCESSFUL")
        self.assertEqual(out["synthetic_excel_step"], "FAILURE")
        self.e["observed_steps"][0]["conclusion"] = "success"
        self.e["job_conclusion"] = "failure"
        for witness in (None, self.pretest_witness() | {"phase":"wrong"}):
            out = inspect(self.e, self.r, witness, require_pretest=True)
            self.assertEqual(out["reason"], "OBSERVED_JOB_NOT_SUCCESSFUL")
            self.assertNotIn("earlier_step_receipt", out)

    def test_new_candidate_requirement_is_wired_in_cli(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            evidence, receipt, witness = (root/name for name in ("e.json", "r.json", "w.json"))
            for path, val in ((evidence, self.e), (receipt, self.r), (witness, self.pretest_witness())):
                path.write_text(json.dumps(val))
            command = [sys.executable, "-B", str(Path(__file__).with_name("inspect_integration_receipt.py")),
                       str(evidence), "--receipt", str(receipt), "--require-pretest"]
            no = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(no.returncode, 3)
            yes = subprocess.run(command + ["--pretest", str(witness)],
                                 check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(no.stdout)["reason"], "REQUIRED_PRETEST_NOT_PROVIDED")
            self.assertEqual(json.loads(yes.stdout)["pretest_identity"], "FIELDS_MATCH_ONLY")
            witness.write_text('{"phase":"BEFORE_PARITY","phase":"AFTER_PARITY"}')
            bad = subprocess.run(command + ["--pretest", str(witness)], capture_output=True, text=True)
            self.assertEqual(bad.returncode, 2)
            self.assertEqual(json.loads(bad.stdout)["reason"], "EVIDENCE_INPUT_UNREADABLE_OR_MALFORMED")
            self.assertNotIn(str(root), bad.stdout + bad.stderr)
            evidence.write_text(json.dumps(self.e | {"job_conclusion":"failure"}))
            known = subprocess.run(command + ["--pretest", str(witness)], capture_output=True, text=True)
            self.assertEqual(known.returncode, 3)
            self.assertEqual(json.loads(known.stdout)["reason"], "OBSERVED_JOB_NOT_SUCCESSFUL")

    def test_pretest_cannot_be_replaced_by_receipt_or_another_workbook(self):
        witness = self.pretest_witness()
        self.assertEqual(inspect(self.e,self.r,self.r)["reason"],"INVALID_PRETEST_IDENTITY")
        for field,value in (("workbook_role","ORDINARY_REVIEW"),("phase","AFTER_PARITY")):
            self.assertEqual(inspect(self.e,self.r,witness | {field:value})["reason"],"INVALID_PRETEST_IDENTITY")
        for field,value in (("run_attempt","1"),("job_id",True),("source_head","e"*40)):
            self.assertEqual(inspect(self.e,self.r,witness | {field:value})["reason"],"PRETEST_IDENTITY_MISMATCH")
        self.assertEqual(inspect(self.e,self.r,witness | {"workbook_sha256":"d"*64})["reason"],"PRETEST_DIGEST_CONFLICT")

    def test_valid_pretest_does_not_rescue_failure_or_authorize_release(self):
        witness = self.pretest_witness()
        out = inspect(self.e | {"job_conclusion":"failure"},self.r,witness)
        self.assertEqual(out["reason"],"OBSERVED_JOB_NOT_SUCCESSFUL")
        self.assertEqual(out["earlier_step_receipt"],"SYNTHETIC_FIELDS_MATCH_ONLY")
        self.e["observed_steps"][0]["conclusion"]="failure"
        out = inspect(self.e | {"job_conclusion":"failure"},self.r,witness)
        self.assertEqual(out["reason"],"OBSERVED_STEP_NOT_SUCCESSFUL")
        self.assertNotIn("pretest_identity",out)
        self.assertEqual(out["release"],"HOLD")

    def test_cli_explicit_null_pretest_is_not_omitted(self):
        with tempfile.TemporaryDirectory() as folder:
            loc = Path(folder)
            for label, data in (("evidence",self.e),("receipt",self.r),("pretest",None)):
                (loc / label).write_text(json.dumps(data),encoding="utf-8")
            cmd = [sys.executable,str(Path(__file__).with_name("inspect_integration_receipt.py")),
                   str(loc/"evidence"),"--receipt",str(loc/"receipt")]
            original = subprocess.run(cmd,check=True,capture_output=True,text=True)
            explicit = subprocess.run(cmd+["--pretest",str(loc/"pretest")],check=True,capture_output=True,text=True)
            self.assertEqual(json.loads(original.stdout)["reason"],"SYNTHETIC_RECEIPT_MATCH_ONLY")
            self.assertEqual(json.loads(explicit.stdout)["reason"],"INVALID_PRETEST_IDENTITY")
            self.assertEqual(json.loads(explicit.stdout)["gate"],"HOLD")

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
