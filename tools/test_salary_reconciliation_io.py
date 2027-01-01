"""Independent salary review CLI refuses duplicate JSON and destination races."""
import contextlib
import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest
from unittest.mock import patch
from test_reconcile_salary_only_from_slip import example
import reconcile_salary_only_from_slip as review

class SalaryReviewIO(unittest.TestCase):
    def setUp(self):
        td=TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path=Path(td.name)
        self.source=self.path/"synthetic.json"
        self.out=self.path/"receipt.json"
        self.normal=json.dumps([example(2025),example(2026)])
    def run_cli(self,payload=None):
        if payload is not None:
            self.source.write_text(payload,encoding="utf-8")
        with patch.object(sys,"argv",["review","--input",str(self.source),"--summary",str(self.out),"--min-cases","2"]), contextlib.redirect_stdout(io.StringIO()):
            return review.main()
    def test_conflicting_or_equal_raw_duplicate_cannot_become_match(self):
        # All alternatives keep the later canonical member, which old json.loads
        # accepts even when an earlier source or confirmation contradicted it.
        transformations=(('"year": 2025','"year": 2026, "year": 2025'),
                         ('"year": 2026','"year": 2026, "year": 2026'),
                         ('"year_end_adjusted": true','"year_end_adjusted": false, "year_end_adjusted": true'),
                         ('"salary_reference": 5200000','"salary_reference": 1, "salary_reference": 5200000'),
                         ('"donation_limit": 109000','"donation_limit": 1, "donation_limit": 109000'),
                         ('"spouse": "none"','"spouse": "general", "spouse": "none"'),
                         ('"municipality": "designated"','"municipality": "standard", "municipality": "designated"'),
                         ('"salary_reference": 5200000','"salary_reference": 5200000, "salary_\\u0072eference": 5200000'))
        for before,after in transformations:
            with self.subTest(key=before.split(":")[0]):
                s=self.normal.replace(before,after,1)
                self.assertNotEqual(s,self.normal)
                self.out.unlink(missing_ok=True)
                with self.assertRaisesRegex(ValueError,"^DUPLICATE_CASE_FIELD$"):
                    self.run_cli(s)
                self.assertFalse(self.out.exists())
                self.assertEqual(self.source.read_text(),s)
    def test_normal_unique_source_returns_unchanged_hold_report(self):
        self.assertEqual(self.run_cli(self.normal),0)
        exact=review.evaluate(json.loads(self.normal),min_cases=2)
        self.assertEqual(json.loads(self.out.read_text()),exact)
        self.assertEqual(exact["release_decision"],"HOLD")
        self.assertEqual(exact["totals"]["MATCH_REFERENCE"],2)
        self.assertEqual(self.source.read_text(),self.normal)
    def test_existing_and_late_peer_are_never_replaced(self):
        self.source.write_text(self.normal,encoding="utf-8")
        self.out.write_bytes(b"peer")
        with self.assertRaisesRegex(ValueError,"^REFUSE_TO_OVERWRITE_EXISTING_REPORT$"):self.run_cli()
        self.assertEqual(self.out.read_bytes(),b"peer")
        self.out.unlink()
        orig_exists=Path.exists
        orig_open=Path.open
        injected=False
        def peer_first(path,*args,**kwargs):
            nonlocal injected
            if path==self.out and not injected:
                injected=True
                with orig_open(path,"xb") as f:f.write(b"late-peer")
            return orig_open(path,*args,**kwargs)
        def old_exists(path):
            # For old code peer appears immediately after negative check.
            if path==self.out and not orig_exists(path):
                return False
            return orig_exists(path)
        with patch.object(Path,"open",peer_first),patch.object(Path,"exists",old_exists):
            with self.assertRaisesRegex(ValueError,"^REFUSE_TO_OVERWRITE_EXISTING_REPORT$"):self.run_cli()
        self.assertTrue(injected)
        self.assertEqual(self.out.read_bytes(),b"late-peer")
        self.assertEqual(self.source.read_text(),self.normal)
    @unittest.skipUnless(hasattr(os,"symlink"),"symlink unavailable")
    def test_broken_symlink_is_not_followed(self):
        self.source.write_text(self.normal,encoding="utf-8")
        target=self.path/"not-created"
        try:self.out.symlink_to(target)
        except OSError:self.skipTest("symlink unavailable on this system")
        with self.assertRaisesRegex(ValueError,"^REFUSE_TO_OVERWRITE_EXISTING_REPORT$"):self.run_cli()
        self.assertTrue(self.out.is_symlink())
        self.assertFalse(target.exists())

if __name__=="__main__":unittest.main()
