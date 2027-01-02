"""Synthetic contract test: stage remains HOLD and printing must be real."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from prepare_official_excel_release import PRINT_SCHEMA, PRINT_FIELDS, check_paper, check_stage, stage, read_private
from unittest.mock import patch

def make_paper():
    return {
        "schema": PRINT_SCHEMA,
        "candidate_archive_sha256": "a" * 64,
        "printed_workbook_sha256": "b" * 64,
        "tax_year": 2026,
        "expected_limit_yen": 109000,
        "observed_limit_yen": 109000,
        "physical_printer_confirmed": True,
        "one_page_a4_checked": True,
        "paper_physically_observed": True,
        "paper_readability_reviewed": True,
        "tax_amounts_cross_checked": True,
        "only_synthetic_data": True,
        "reviewer_role": "qa_operator",
        "manual_human_review": True,
        "release_decision": "HOLD",
    }

class OfficialStagingTest(unittest.TestCase):
    def test_claim_remains_hold(self):
        p = make_paper()
        self.assertEqual(set(p), PRINT_FIELDS)
        check_paper(p, "a" * 64, "b" * 64)
        self.assertEqual(p["release_decision"], "HOLD")

    def test_unsigned_stage_uses_versioned_generic_paper_receipt(self):
        from prepare_official_excel_release import PRINT_SCHEMA
        self.assertEqual(PRINT_SCHEMA, "furusato-physical-paper-manual/v2")
        self.assertIn("candidate_archive_sha256", PRINT_FIELDS)
        self.assertNotIn("signed_candidate_archive_sha256", PRINT_FIELDS)
        with self.assertRaisesRegex(ValueError, "PAPER_REVIEW_FIELDS_INVALID"):
            check_paper(dict(make_paper(),
                             signed_candidate_archive_sha256="a" * 64),
                        "a" * 64, "b" * 64)

    def test_bad_paper_rejected(self):
        for key, value in (
            ("paper_physically_observed", False),
            ("paper_readability_reviewed", False),
            ("physical_printer_confirmed", False),
            ("manual_human_review", False),
            ("only_synthetic_data", False),
            ("candidate_archive_sha256", "c" * 64),
            ("printed_workbook_sha256", "c" * 64),
            ("observed_limit_yen", 110000),
            ("reviewer_role", "release_operator"),
            ("release_decision", "APPROVED"),
        ):
            with self.subTest(key=key):
                sample = dict(make_paper(), **{key: value})
                with self.assertRaises(ValueError):
                    check_paper(sample, "a" * 64, "b" * 64)
        with self.assertRaisesRegex(ValueError, "FIELDS_INVALID"):
            check_paper(dict(make_paper(), taxpayer_name="PRIVATE"),
                        "a" * 64, "b" * 64)

    def test_private_staging_evidence_rejects_conflicting_json_keys(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "private-review.json"
            source.write_text('{"release_decision":"HOLD","release_decision":"PASS"}',
                              encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "DUPLICATE_RELEASE_EVIDENCE_JSON_KEY"):
                read_private(source)
            source.write_text('{"tax_year":NaN}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "NONFINITE_RELEASE_EVIDENCE_JSON"):
                read_private(source)

    def test_paper_is_optional_for_offline_staging(self):
        expected = {"candidate_archive_sha256": "a" * 64,
                    "candidate_workbook_sha256": "b" * 64,
                    "candidate_reader_sha256": "c" * 64,
                    "private_review_records": 5}
        with patch("prepare_official_excel_release.verify", return_value=expected) as verifier:
            report = check_stage("a" * 40, 123, "v4.18.36", Path("synthetic.zip"),
                                 "a" * 64, {}, {}, None)
            self.assertEqual(report["physical_paper_requirement"], "NOT_REQUIRED")
            self.assertIsNone(report["print_report_sha256"])
            self.assertEqual(report["release_decision"], "HOLD")
            verifier.assert_called_once()
            with self.assertRaisesRegex(ValueError, "OPTIONAL_PAPER_EVIDENCE_RECORD_MISSING"):
                check_stage("a" * 40, 123, "v4.18.36", Path("synthetic.zip"),
                            "a" * 64, {}, {}, None, paper_digest="d" * 64)
            with self.assertRaisesRegex(ValueError, "OPTIONAL_PAPER_EVIDENCE_SHA256_INVALID"):
                check_stage("a" * 40, 123, "v4.18.36", Path("synthetic.zip"),
                            "a" * 64, {}, {}, None, paper=make_paper(), paper_digest="bad")

    def test_paper_record_hash_is_bound_to_bytes_actually_checked(self):
        import contextlib
        import io
        import json
        import sys
        from prepare_official_excel_release import main

        preflight = {"candidate_archive_sha256": "a" * 64,
                     "candidate_workbook_sha256": "b" * 64,
                     "candidate_reader_sha256": "c" * 64, "private_review_records": 5}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            paper = root / "paper.json"
            other = root / "synthetic.json"
            other.write_text("{}", encoding="utf-8")
            argv = ["stage", "--head", "a" * 40, "--version", "v4.18.36",
                    "--run-id", "123", "--expected-sha256", "a" * 64,
                    "--candidate", str(root / "synthetic.zip"),
                    "--ci-receipt", str(other), "--private-manifest", str(other),
                    "--output-folder", str(root / "never-created"),
                    "--physical-paper-review", str(paper)]
            for original_ok, next_ok in ((True, True), (True, False), (False, True)):
                with self.subTest(original_ok=original_ok, next_ok=next_ok):
                    initial = dict(make_paper(), paper_physically_observed=original_ok)
                    # Hash the actual representation, not a JSON reserialization.
                    first_bytes = (json.dumps(initial, indent=2).replace("\n", "\r\n")
                                   + "\r\n").encode("utf-8-sig")
                    paper.write_bytes(first_bytes)
                    replacement = root / "next-review.json"
                    replacement.write_text(json.dumps(dict(make_paper(),
                        paper_physically_observed=next_ok)), encoding="utf-8")
                    ordinary_open = Path.open
                    reads = []

                    def marked_open(path, *args, **kwargs):
                        stream = ordinary_open(path, *args, **kwargs)
                        if path != paper:
                            return stream
                        reads.append(path)
                        if len(reads) != 1:
                            return stream

                        @contextlib.contextmanager
                        def save_other_revision_after_read():
                            with stream as opened:
                                yield opened
                            replacement.replace(paper)
                        return save_other_revision_after_read()

                    with patch.object(Path, "open", marked_open), patch.object(sys, "argv", argv), \
                         patch("prepare_official_excel_release.verify", return_value=preflight), \
                         patch("prepare_official_excel_release.stage") as staging, \
                         contextlib.redirect_stdout(io.StringIO()):
                        rc = main()
                    if original_ok:
                        self.assertEqual(rc, 0)
                        report = staging.call_args.args[-1]
                        self.assertEqual(report["print_report_sha256"],
                                         hashlib.sha256(first_bytes).hexdigest())
                        self.assertEqual(report["release_decision"], "HOLD")
                    else:
                        self.assertEqual(rc, 2)
                        staging.assert_not_called()
                    self.assertEqual(len(reads), 1)
                    self.assertNotEqual(paper.read_bytes(), first_bytes)
                    self.assertFalse((root / "never-created").exists())

    def test_private_review_snapshot_size_limits(self):
        with tempfile.TemporaryDirectory() as d:
            source = Path(d) / "synthetic-review.json"
            for size in (0, 1, 2, 511999, 512000, 512001):
                with self.subTest(size=size):
                    source.write_bytes(b"{}"[:size] + b" " * max(0, size-2))
                    if size == 0 or size > 512000:
                        with self.assertRaisesRegex(ValueError, "INVALID_LOCAL_REVIEW_EVIDENCE"):
                            read_private(source)
                    elif size == 1:
                        with self.assertRaises(ValueError):
                            read_private(source)
                    else:
                        self.assertEqual(read_private(source), {})

    def test_staging_is_exact_and_cannot_publish(self):
        with tempfile.TemporaryDirectory() as d:
            original = Path(d) / "sample.bin"
            original.write_bytes(b"anonymous-synthetic-test")
            h = hashlib.sha256(original.read_bytes()).hexdigest()
            report = {"version": "v4.18.34",
                      "candidate_archive_sha256": h, "release_decision": "HOLD"}
            folder = Path(d) / "stage"
            copied = stage(original, folder, "v4.18.34", report)
            self.assertEqual(copied.read_bytes(), original.read_bytes())
            self.assertIn(h, (folder / "SHA256SUMS.txt").read_text())
            self.assertEqual(copied.name, "Furusato_nouzei_v4.18.34_ReadyToUse.zip")
            self.assertIn('"release_decision": "HOLD"', (folder / "release-preflight-v4.18.34.json").read_text())
            with self.assertRaisesRegex(ValueError, "ALREADY_EXISTS"):
                stage(original, folder, "v4.18.34", report)
            original.write_bytes(b"modified")
            with self.assertRaisesRegex(ValueError, "SOURCE_CHANGED"):
                stage(original, Path(d) / "new", "v4.18.34", report)

def load_tests(loader, tests, pattern):
    if pattern is None:
        from test_candidate_evidence_diagnostics import CandidateEvidenceDiagnostics
        tests.addTests(loader.loadTestsFromTestCase(CandidateEvidenceDiagnostics))
    return tests


if __name__ == "__main__":
    unittest.main(verbosity=2)
