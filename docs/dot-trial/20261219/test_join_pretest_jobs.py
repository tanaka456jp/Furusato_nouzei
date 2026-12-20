"""Synthetic tests only. No authentic receipt, network, Excel or Runner."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import inspect_integration_receipt as receipt
import join_pretest_jobs as join

H = "a" * 40
D = "b" * 64
KEYS = dict(source_head=H, run_id="43", run_attempt="2")
RAW = dict(KEYS, schema=join.RAW_SCHEMA, phase=join.PHASE, workbook_role=join.ROLE,
           workbook_sha256=D, job_key=join.LOGICAL_JOB, repository=join.REPOSITORY, workflow=join.WORKFLOW)
RUN = dict(id=43, run_attempt=2, head_sha=H, event="pull_request", workflow_id=join.WORKFLOW_ID,
           path=join.WORKFLOW, repository={"full_name": join.REPOSITORY},
           pull_requests=[{"number": 9, "head": {"sha": H}}])
JOB = {"id": 17, "name": "excel", "run_id": 43, "run_attempt": 2, "head_sha": H,
       "runner_name": join.RUNNER_NAME, "workflow_name": join.WORKFLOW_NAME,
       "steps": [{"number": 8, "name": join.STEP, "status":"completed", "conclusion":"success"}]}
LISTING = {"total_count": 2, "jobs": [JOB, {"id": 18, "name": "static", "run_id": 43, "run_attempt": 2}]}


def observe(listing):
    return {"url": "https://api.github.com/repos/tanaka456jp/Furusato_nouzei/actions/runs/43"
                   "/attempts/2/jobs?page=1&per_page=100",
            "status": 200, "has_next": False, "body": listing}


def rec(case):
    return {**receipt.FIXED, "elapsed_seconds": 1, **KEYS, "workbook_sha256": case}


class WitnessTest(unittest.TestCase):
    def test_joins_numeric_id_without_claiming_acceptance(self):
        w = join.join_pretest(RAW, RUN, observe(LISTING), **KEYS)
        self.assertEqual(w["job_id"], 17)
        self.assertEqual(set(w), receipt.PRETEST_FIELDS)
        self.assertNotIn("job_key", w)
        self.assertNotIn("authenticity", w)

    def test_matching_roundtrip_keeps_release_and_authenticity_unverified(self):
        evidence = dict(KEYS, job_id=17, job_status="completed", job_conclusion="success",
                        observed_steps=[{"status": "completed", "conclusion": "success", "name": join.STEP}])
        w = join.join_pretest(RAW, RUN, observe(LISTING), **KEYS)
        a = receipt.inspect(evidence, rec(D), w)
        self.assertEqual((a["reason"], a["gate"], a["artifact_authenticity"]),
                         ("SYNTHETIC_RECEIPT_MATCH_ONLY", "HOLD", "NOT_VERIFIED"))
        self.assertEqual(receipt.inspect(evidence, rec("c"*64), w)["reason"], "RECEIPT_IDENTITY_MISMATCH")
        evidence["observed_steps"][0]["conclusion"] = "failure"
        self.assertEqual(receipt.inspect(evidence, rec(D), w)["reason"], "OBSERVED_STEP_NOT_SUCCESSFUL")

    def test_wrong_attempt_and_noninteger_id(self):
        for patch in ({"run_attempt": 1}, {"id": True}, {"id": "17"}, {"run_id": 44}):
            with self.subTest(patch=patch):
                v = deepcopy(LISTING)
                v["jobs"][0].update(patch)
                with self.assertRaisesRegex(ValueError, "INVALID_JOB_LIST_IDENTITY"):
                    join.join_pretest(RAW, RUN, observe(v), **KEYS)

    def test_wrong_repositories_workflows_and_prs(self):
        for patch in ({"event": "workflow_dispatch"}, {"repository": {"full_name":"example/wrong"}},
                      {"path": ".github/workflows/other.yml"}, {"workflow_id": 1}, {"pull_requests":[]},
                      {"pull_requests":[{"number":9,"head":{"sha":"c"*40}}]}):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "UNEXPECTED_REPOSITORY"):
                join.join_pretest(RAW, RUN | patch, observe(LISTING), **KEYS)

    def test_incomplete_list_and_duplicate_ids(self):
        for listing in (LISTING | {"total_count": 3}, LISTING | {"total_count": True},
                        LISTING | {"total_count": 101}, LISTING | {"jobs": [JOB, JOB]}):
            with self.subTest(listing=listing), self.assertRaises(ValueError):
                join.join_pretest(RAW, RUN, observe(listing), **KEYS)

    def test_wrong_job_name_and_duplicate_excel(self):
        for jobs in ([JOB | {"name": "not-excel"}], [JOB, JOB | {"id": 19}]):
            with self.subTest(jobs=jobs), self.assertRaisesRegex(ValueError, "MISSING_OR_AMBIGUOUS_EXCEL_JOB"):
                join.join_pretest(RAW, RUN, observe({"total_count": len(jobs), "jobs": jobs}), **KEYS)

    def test_wrong_sha_wrong_runner_wrong_title(self):
        for patch in ({"head_sha": "c"*40}, {"runner_name": "wrong"}, {"workflow_name": "wrong"}):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "JOB_SHA_OR_RUNNER_MISMATCH"):
                join.join_pretest(RAW, RUN, observe({"total_count": 1, "jobs": [JOB | patch]}), **KEYS)

    def test_wrong_step_and_duplicate_step_number(self):
        for steps in ([], [JOB["steps"][0], {"number":8,"name":"extra"}], [JOB["steps"][0],
                        {"number":9,"name":join.STEP}]):
            with self.subTest(steps=steps), self.assertRaisesRegex(ValueError, "MISSING_OR_AMBIGUOUS_PARITY_STEP"):
                join.join_pretest(RAW, RUN, observe({"total_count": 1, "jobs": [JOB | {"steps":steps}]}), **KEYS)

    def test_skipped_missing_and_inconsistent_step_has_no_witness(self):
        for patch in ({}, {"status":"completed","conclusion":"skipped"},
                      {"status":"completed","conclusion":"cancelled"},
                      {"status":"queued","conclusion":None},
                      {"status":"in_progress"}, {"status":"in_progress","conclusion":"success"},
                      {"status":"completed","conclusion":None}):
            v = deepcopy(LISTING)
            v["jobs"][0]["steps"] = [dict(number=8,name=join.STEP,**patch)]
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "NOT_OBSERVED_EXECUTING"):
                join.join_pretest(RAW, RUN, observe(v), **KEYS)

    def test_entered_step_does_not_imply_parity_pass(self):
        for status, conclusion in (("in_progress",None),("completed","failure"),("completed","timed_out")):
            v = deepcopy(LISTING)
            v["jobs"][0]["steps"][0].update(status=status,conclusion=conclusion)
            with self.subTest(status=status,conclusion=conclusion):
                w = join.join_pretest(RAW, RUN, observe(v), **KEYS)
                self.assertEqual((w["phase"],w["job_id"]), (join.PHASE,17))
                evidence = dict(KEYS,job_id=17,job_status=status,job_conclusion=conclusion,
                                observed_steps=v["jobs"][0]["steps"])
                self.assertEqual(receipt.inspect(evidence, rec(D), w)["gate"],"HOLD")

    def test_integral_workflow_and_pr_identity_required(self):
        for patch in ({"workflow_id": float(join.WORKFLOW_ID)},
                      {"pull_requests":[{"number":9.0,"head":{"sha":H}}]}):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError,"UNEXPECTED_REPOSITORY"):
                join.join_pretest(RAW,RUN | patch,observe(LISTING),**KEYS)

    def test_raw_mismatch_has_no_witness(self):
        for patch in ({ "run_attempt": "1"}, {"job_key": "17"}, {"job_id": 17}, {"phase": "AFTER_PARITY"},
                      {"workbook_sha256": "x"*64}, {"workbook_role": "SOURCE_ONLY"}):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "INVALID_RUNNER_PRETEST_FIELDS"):
                join.join_pretest(RAW | patch, RUN, observe(LISTING), **KEYS)

    def test_unverified_fetch_metadata(self):
        for patch in ({"url":"https://api.github.com/repos/tanaka456jp/Furusato_nouzei/actions/runs/43/jobs"},
                      {"url":observe(LISTING)["url"].replace("/attempts/2/","/attempts/1/")},
                      {"url":observe(LISTING)["url"].replace("api.github.com","example.test")},
                      {"status":404}, {"has_next":True}, {"has_next":None}):
            with self.subTest(patch=patch), self.assertRaisesRegex(ValueError, "UNVERIFIED_ATTEMPT"):
                join.join_pretest(RAW, RUN, observe(LISTING) | patch, **KEYS)

    def test_cli_synthetic_and_duplicate_json(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            for f, val in (("raw.json", RAW), ("run.json", RUN), ("jobs.json", observe(LISTING))):
                (root / f).write_text(json.dumps(val), encoding="utf-8")
            cmd = [sys.executable, "-B", join.__file__, *(str(root / f) for f in
                   ("raw.json", "run.json", "jobs.json")), "--head", H, "--run", "43", "--attempt", "2"]
            result = subprocess.run(cmd, capture_output=True, text=True, check=True, timeout=10)
            self.assertEqual(json.loads(result.stdout)["job_id"], 17)
            (root / "raw.json").write_text('{"schema":"repeated","schema":"repeated"}')
            fail = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            self.assertEqual((fail.returncode, fail.stdout), (2, ""))
            self.assertIn("DUPLICATE_JSON_KEY", fail.stderr)


if __name__ == "__main__":
    unittest.main()
