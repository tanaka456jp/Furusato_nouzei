"""One-output atomicity only: no real data or multi-file commit claim."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
from pathlib import Path
import runpy
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import pymupdf
import withholding_reader as reader

OLD = b"previous successful output\n"
FIXTURE = b'{"schema":"furusato-withholding/v1","year":2025,"fields":{"salary_gross":5000000,"income_tax_withheld":0,"social_insurance":700000}}'


class AtomicCliOutput(unittest.TestCase):
    def setUp(self):
        scope = TemporaryDirectory()
        self.addCleanup(scope.cleanup)
        self.root = Path(scope.name)
        self.src = self.root/"synthetic.json"
        self.src.write_bytes(FIXTURE)
        self.pdf = self.root/"synthetic.pdf"
        with pymupdf.open() as doc:
            doc.new_page()
            doc.save(self.pdf)
        self.output = self.root/"output"
        self.output.write_bytes(OLD)

    def invoke(self, *args, src=None):
        out, err = io.StringIO(), io.StringIO()
        argv = [str(reader.__file__), "--input", str(src or self.src),
                "--output", str(self.output), *args]
        with patch.object(sys, "argv", argv), redirect_stdout(out), redirect_stderr(err):
            try:
                runpy.run_path(str(reader.__file__), run_name="__main__")
            except SystemExit as exc:
                return exc.code, out.getvalue(), err.getvalue()
        return 0, out.getvalue(), err.getvalue()

    def assert_clean(self):
        self.assertEqual(sorted(p.name for p in self.root.iterdir()),
                         ["output", "synthetic.json", "synthetic.pdf"])
        self.assertEqual(self.src.read_bytes(), FIXTURE)

    def test_json_sync_failure_preserves_old_and_skips_bridge(self):
        with patch.object(os, "fsync", side_effect=OSError("simulated sync failure")):
            result = self.invoke("--bridge", str(self.root/"handoff.tsv"))
        self.assertEqual(result, (2, "", "READ_ERROR_OSError\n"))
        self.assertEqual(self.output.read_bytes(), OLD)
        self.assert_clean()

    def test_json_final_replace_failure_leaves_old_and_no_temp(self):
        with patch.object(os, "replace", side_effect=PermissionError("simulated file lock")):
            result = self.invoke()
        self.assertEqual(result, (2, "", "READ_ERROR_PermissionError\n"))
        self.assertEqual(self.output.read_bytes(), OLD)
        self.assert_clean()

    def test_page_count_replace_failure_preserves_previous_result(self):
        with patch.object(os, "replace", side_effect=PermissionError("simulated file lock")):
            result = self.invoke("--page-count", src=self.pdf)
        self.assertEqual(result, (2, "", "READ_ERROR_PermissionError\n"))
        self.assertEqual(self.output.read_bytes(), OLD)
        self.assert_clean()

    def test_page_count_rejects_auto_reference_before_replacing_old(self):
        self.assertEqual(self.invoke("--page-count", "--auto-reference-year", "2026", src=self.pdf),
                         (2, "", "READ_ERROR_ValueError\n"))
        self.assertEqual(self.output.read_bytes(), OLD)
        self.assert_clean()

    def test_batch_mode_rejects_single_auto_reference_before_any_output(self):
        self.output.unlink()
        for args in (("--auto-reference-year","2026"),
                     ("--auto-reference-year","2025","--batch-target-year","2026")):
            with self.subTest(args=args):
                self.assertEqual(self.invoke("--batch-bridge", *args, src=self.pdf),
                                 (2, "", "READ_ERROR_ValueError\n"))
                self.assertFalse(self.output.exists())
        self.output.write_bytes(OLD)
        self.assertEqual(self.invoke("--batch-bridge","--auto-reference-year","2026",src=self.pdf),
                         (2,"","READ_ERROR_ValueError\n"))
        self.assertEqual(self.output.read_bytes(),OLD)
        self.assert_clean()

    def test_page_count_success_preserves_ascii_contract(self):
        self.assertEqual(self.invoke("--page-count", src=self.pdf), (0, "PAGE_COUNT_READY\n", ""))
        self.assertEqual(self.output.read_text(encoding="ascii"), "1\n")
        self.assert_clean()

    def test_later_bridge_failure_is_not_a_two_file_transaction(self):
        bridge = self.root/"existing.tsv"
        bridge.write_bytes(OLD)
        replace = os.replace

        def replace_except_bridge(staged, target):
            if Path(target) == bridge:
                raise PermissionError("simulated bridge file lock")
            return replace(staged, target)

        with patch.object(os, "replace", side_effect=replace_except_bridge):
            result = self.invoke("--bridge", str(bridge))
        self.assertEqual(result, (2, "", "READ_ERROR_PermissionError\n"))
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["fields"]["salary_gross"], 5000000)
        self.assertEqual(bridge.read_bytes(), OLD)
        bridge.unlink()
        self.assert_clean()

    def test_json_success_preserves_schema_and_original(self):
        rc, out, err = self.invoke()
        self.assertEqual((rc, err), (0, ""))
        self.assertTrue(out.startswith("READER_"))
        self.assertEqual(json.loads(self.output.read_text(encoding="utf-8"))["fields"]["salary_gross"], 5000000)
        self.assert_clean()


def load_tests(loader, tests, pattern):
    # Explicit CI invocation includes the new real-file gate. Discovery
    # finds the separate test file itself, so do not add it twice.
    if pattern is None:
        from test_structured_amount_cli_gate import AmountCliGate
        tests.addTests(loader.loadTestsFromTestCase(AmountCliGate))
        from test_structured_json_key_gate import StructuredJsonKeyGate
        tests.addTests(loader.loadTestsFromTestCase(StructuredJsonKeyGate))
    return tests


if __name__ == "__main__":
    unittest.main(verbosity=2)
