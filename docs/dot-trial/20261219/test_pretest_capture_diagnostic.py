"""R2 metadata-only diagnostics. No authentic files or Actions execution."""
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import join_pretest_jobs as join
from test_join_pretest_jobs import JOB, KEYS, RAW, RUN, observe

S=("completed","success")
F=("completed","failure")
K=("completed","skipped")
Q=("queued",None)
A=("in_progress",None)

def jobs(states):
    steps=[{"number": 21+i, "name": name, "status": st, "conclusion": result}
           for i, ((_,name),(st,result)) in enumerate(zip(join.CAPTURE_STEPS,states))]
    return observe({"total_count":1,"jobs":[JOB | {"steps":steps}]})

class CaptureOnly(unittest.TestCase):
    def test_readback_failure_can_report_upload_but_never_parity_witness(self):
        listing=jobs((S,S,F,K))
        result=join.diagnose_capture(RAW,RUN,listing,**KEYS)
        self.assertEqual(result["steps"]["upload"]["conclusion"],"success")
        self.assertEqual(result["steps"]["readback"]["conclusion"],"failure")
        self.assertFalse(result["steps"]["parity"]["execution_observed_in_metadata"])
        self.assertEqual(result["artifact_presence_and_authenticity"],"NOT_VERIFIED")
        self.assertEqual((result["gate"],result["release_allowed"]),("HOLD",False))
        self.assertNotIn("schema",result)
        self.assertNotIn("workbook_sha256",result)
        with self.assertRaisesRegex(ValueError,"PARITY_STEP_NOT_OBSERVED_EXECUTING"):
            join.join_pretest(RAW,RUN,listing,**KEYS)

    def test_completed_prechecks_not_a_report_or_acceptance(self):
        for result_state in (Q,A,S,F,("completed","timed_out"),("completed","cancelled")):
            with self.subTest(result_state=result_state):
                result=join.diagnose_capture(RAW,RUN,jobs((S,S,S,result_state)),**KEYS)
                self.assertEqual(result["excel_acceptance"],"NOT_VERIFIED")
                self.assertEqual(result["gate"],"HOLD")
                self.assertFalse(result["release_allowed"])

    def test_rejects_downstream_started_with_missing_success(self):
        for states in ((A,A,Q,Q),(S,F,S,Q),(S,S,F,A),(K,K,K,S)):
            with self.subTest(states=states),self.assertRaisesRegex(ValueError,"PREREQUISITE"):
                join.diagnose_capture(RAW,RUN,jobs(states),**KEYS)

    def test_observation_is_still_bound(self):
        for raw,run,patch in ((RAW | {"workbook_sha256":"x"},RUN,{}),
                              (RAW,RUN | {"run_attempt":4},{}),(RAW,RUN,{"has_next":True})):
            with self.subTest(raw=raw,run=run,patch=patch),self.assertRaises(ValueError):
                join.diagnose_capture(raw,run,jobs((S,S,S,Q)) | patch,**KEYS)

    def test_requires_exact_unique_ordered_steps_and_pairs(self):
        for transform in (lambda s:s.pop(0),lambda s:s[0].update(number=30),
                          lambda s:s[1].update(name=s[0]["name"]),
                          lambda s:s[0].update(conclusion=None),
                          lambda s:s[1].pop("conclusion")):
            listing=jobs((S,S,S,Q))
            transform(listing["body"]["jobs"][0]["steps"])
            with self.assertRaises(ValueError): join.diagnose_capture(RAW,RUN,listing,**KEYS)

    def test_cli_opt_in_and_default_exit_diverge(self):
        with tempfile.TemporaryDirectory() as temp:
            tmp=Path(temp)
            files=[tmp/n for n in ("raw.json","run.json","jobs.json")]
            for path,value in zip(files,(RAW,RUN,jobs((S,S,F,K))),strict=True):
                path.write_text(json.dumps(value),encoding="utf-8")
            cmd=[sys.executable,str(Path(join.__file__)),*map(str,files),"--head",KEYS["source_head"],
                 "--run",KEYS["run_id"],"--attempt",KEYS["run_attempt"]]
            def call(*flags): return subprocess.run(cmd+list(flags),text=True,capture_output=True)
            default, diagnostic=call(),call("--capture-diagnostic")
            self.assertEqual((default.returncode,default.stdout),(2,""))
            self.assertEqual((diagnostic.returncode,diagnostic.stderr),(0,""))
            self.assertEqual(json.loads(diagnostic.stdout)["classification"],"CAPTURE_STEP_DIAGNOSTIC_ONLY")


if __name__ == "__main__":
    unittest.main(verbosity=2)
