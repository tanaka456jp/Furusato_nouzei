"""Synthetic-only pretest capture; no Excel, workflow or hosted runner."""
from pathlib import Path
import hashlib
import json
import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zipfile

from capture_integration_pretest import capture, regular_stable_book_hash, RECEIPT
from join_pretest_jobs import RAW_FIELDS, join_pretest, REPOSITORY, WORKFLOW, WORKFLOW_ID, WORKFLOW_NAME, STEP

HEAD = "a" * 40


class Capture(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.work = self.root / "furusato-12-2"
        self.stage = self.work / "integration-review-only"
        self.stage.mkdir(parents=True)
        self.book = self.stage / "Furusato_nouzei.xlsm"
        self.env = {"GITHUB_REPOSITORY": REPOSITORY, "GITHUB_EVENT_NAME": "pull_request",
                    "GITHUB_REF": "refs/pull/9/merge", "GITHUB_JOB": "excel",
                    "GITHUB_WORKFLOW": WORKFLOW_NAME, "RUNNER_NAME": "PC1-Furusato-Excel",
                    "GITHUB_RUN_ID": "12", "GITHUB_RUN_ATTEMPT": "2"}
        self.build()

    def build(self, include_macro=True):
        with zipfile.ZipFile(self.book, "w") as package:
            package.writestr("[Content_Types].xml", "fixture only")
            package.writestr("xl/workbook.xml", "fixture only")
            if include_macro:
                package.writestr("xl/vbaProject.bin", "inert synthetic data")

    def invoke(self, **changes):
        env = self.env | changes
        return capture(self.root, env, checked_out_head=HEAD, expected_head=HEAD)

    def test_hash_same_bytes_and_only_schema_fields(self):
        x = self.invoke()
        self.assertEqual(set(x), RAW_FIELDS)
        self.assertEqual(x["workbook_sha256"], hashlib.sha256(self.book.read_bytes()).hexdigest())
        self.assertEqual(json.loads((self.work / RECEIPT).read_text()), x)
        self.assertNotIn(str(self.root), json.dumps(x))
        self.assertNotIn("acceptance", json.dumps(x))

    def test_separate_metadata_join_binds_same_attempt(self):
        x = self.invoke()
        run = {"id": 12, "run_attempt": 2, "head_sha": HEAD, "event": "pull_request",
               "workflow_id": WORKFLOW_ID, "path": WORKFLOW, "repository": {"full_name": REPOSITORY},
               "pull_requests": [{"number": 9, "head": {"sha": HEAD}}]}
        j = {"id": 7, "run_id": 12, "run_attempt": 2, "name": "excel", "head_sha": HEAD,
             "runner_name": "PC1-Furusato-Excel", "workflow_name": WORKFLOW_NAME,
             "steps": [{"number": 8, "name": STEP, "status":"in_progress", "conclusion":None}]}
        observed = {"url": f"https://api.github.com/repos/{REPOSITORY}/actions/runs/12/attempts/2/jobs?page=1&per_page=100",
                    "status": 200, "has_next": False, "body": {"total_count": 1, "jobs": [j]}}
        result = join_pretest(x, run, observed, source_head=HEAD, run_id="12", run_attempt="2")
        self.assertEqual(result["job_id"], 7)
        self.assertEqual(result["workbook_sha256"], x["workbook_sha256"])
        j["run_attempt"] = 1
        with self.assertRaises(ValueError):
            join_pretest(x, run, observed, source_head=HEAD, run_id="12", run_attempt="2")

    def test_existing_receipt_is_not_overwritten(self):
        p = self.work / RECEIPT
        p.write_text("prior")
        with self.assertRaisesRegex(ValueError, "ALREADY_EXISTS"):
            self.invoke()
        self.assertEqual(p.read_text(), "prior")

    def test_link_failure_has_no_fallback(self):
        with patch("capture_integration_pretest.os.link", side_effect=OSError("fixture")):
            with self.assertRaises(OSError):
                self.invoke()
        self.assertFalse((self.work / RECEIPT).exists())

    def test_release_or_wrong_pr_context_refused(self):
        for key, value in (("GITHUB_REF", "refs/pull/5/merge"),
                           ("GITHUB_EVENT_NAME", "workflow_dispatch"), ("RUNNER_NAME", "wrong"),
                           ("GITHUB_JOB", "document_reader"), ("GITHUB_REPOSITORY", "other/repo"),
                           ("GITHUB_RUN_ATTEMPT", "02"), ("GITHUB_RUN_ID", "12/../99")):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.invoke(**{key: value})
        self.assertFalse((self.work / RECEIPT).exists())

    def test_checkout_and_exact_workbook_role(self):
        with self.assertRaisesRegex(ValueError, "CHECKOUT_MISMATCH"):
            capture(self.root, self.env, checked_out_head="b"*40, expected_head=HEAD)
        self.book.rename(self.stage / "Other.xlsm")
        with self.assertRaises(FileNotFoundError):
            self.invoke()

    def test_bad_workbook_format_does_not_emit_evidence(self):
        self.build(include_macro=False)
        with self.assertRaisesRegex(ValueError, "PACKAGE_HOLD"):
            self.invoke()
        self.assertFalse((self.work / RECEIPT).exists())

    def test_empty_required_part_does_not_emit_evidence(self):
        parts = ("[Content_Types].xml", "xl/workbook.xml", "xl/vbaProject.bin")
        for empty in parts:
            with self.subTest(part=empty):
                with zipfile.ZipFile(self.book, "w") as package:
                    for part in parts:
                        package.writestr(part, b"" if part == empty else b"fixture only")
                with self.assertRaisesRegex(ValueError, "PRETEST_XLSM_PART_HOLD"):
                    self.invoke()
                self.assertFalse((self.work / RECEIPT).exists())

    def test_corrupt_inert_required_part_does_not_emit_evidence(self):
        old = b"inert synthetic data"
        raw = self.book.read_bytes()
        self.assertEqual(raw.count(old), 1)
        self.book.write_bytes(raw.replace(old, b"X" + old[1:], 1))
        with self.assertRaisesRegex(ValueError, "PRETEST_XLSM_PART_HOLD"):
            self.invoke()
        self.assertFalse((self.work / RECEIPT).exists())

    def test_bounded_required_parts_allow_deflate(self):
        with zipfile.ZipFile(self.book, "w", compression=zipfile.ZIP_DEFLATED) as package:
            for part in ("[Content_Types].xml", "xl/workbook.xml", "xl/vbaProject.bin"):
                package.writestr(part, b"fixture only")
        with patch("capture_integration_pretest.MAX_REQUIRED_PART", 8):
            with self.assertRaisesRegex(ValueError, "PRETEST_XLSM_PART_HOLD"):
                self.invoke()
        self.assertFalse((self.work / RECEIPT).exists())
        self.assertEqual(self.invoke()["workbook_sha256"],
                         hashlib.sha256(self.book.read_bytes()).hexdigest())

    def test_source_link_is_not_followed(self):
        moved = self.root / "unrelated.xlsm"
        self.book.rename(moved)
        try:
            self.book.symlink_to(moved)
        except (OSError, NotImplementedError):
            self.skipTest("symlinks unavailable")
        with self.assertRaisesRegex(ValueError, "NOT_REGULAR"):
            self.invoke()

    def test_file_replacement_while_capturing_is_rejected(self):
        original = zipfile.ZipFile
        def open_then_replace(stream):
            package = original(stream)
            moved = self.stage / "old.xlsm"
            self.book.rename(moved)
            self.book.write_bytes(moved.read_bytes())
            return package
        with patch("capture_integration_pretest.zipfile.ZipFile", side_effect=open_then_replace):
            with self.assertRaisesRegex(ValueError, "BOOK_CHANGED"):
                self.invoke()
        self.assertFalse((self.work / RECEIPT).exists())


    def test_post_digest_replacement_before_publication_is_rejected(self):
        def after_digest(book):
            receipt_values = regular_stable_book_hash(book)
            moved = self.stage / "earlier.xlsm"
            self.book.rename(moved)
            self.book.write_bytes(moved.read_bytes())
            return receipt_values
        with patch("capture_integration_pretest.regular_stable_book_hash", side_effect=after_digest):
            with self.assertRaisesRegex(ValueError, "BOOK_CHANGED"):
                self.invoke()
        self.assertFalse((self.work / RECEIPT).exists())


if __name__ == "__main__":
    unittest.main()
