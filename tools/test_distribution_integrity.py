"""Synthetic-only negative tests of Windows ZIP distribution integrity."""
import hashlib
import tempfile
import unittest
import warnings
import zipfile
from pathlib import Path
from unittest.mock import patch

import verify_distribution_integrity as integrity

from verify_distribution_integrity import REQUIRED, SCHEMA, inspect_package


class DistributionIntegrityTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.package = Path(self.tmp.name) / "review.zip"
        self.contents = {name: (b"MZ" + b"Z" * 15000
                               if name.endswith(".exe") else b"synthetic public test")
                         for name in REQUIRED}

    def write_package(self, contents):
        with zipfile.ZipFile(self.package, "w", zipfile.ZIP_DEFLATED) as out:
            for name, blob in contents.items():
                out.writestr(name, blob)

    def test_healthy_zip_never_authorizes_release(self):
        self.write_package(self.contents)
        sha = hashlib.sha256(self.package.read_bytes()).hexdigest()
        result = inspect_package(self.package, expected_sha256=sha)
        self.assertEqual(result["schema"], SCHEMA)
        self.assertEqual(result["release_decision"], "HOLD")
        self.assertEqual(result["authenticode"], "NOT_VERIFIED_BY_THIS_TOOL")
        self.assertEqual(set(result["member_sha256"]), REQUIRED)
        self.assertNotIn("synthetic public test", str(result))

    def test_missing_binary_or_added_python_source_is_rejected(self):
        for altered in ({k: v for k, v in self.contents.items() if not k.endswith(".exe")},
                        dict(self.contents, **{"withholding_reader.py": b"code"})):
            self.write_package(altered)
            with self.assertRaises(ValueError):
                inspect_package(self.package)

    def test_duplicate_and_traversal_entries_are_rejected(self):
        self.write_package(self.contents)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)
            with zipfile.ZipFile(self.package, "a") as out:
                out.writestr("README.txt", b"duplicate")
        with self.assertRaises(ValueError):
            inspect_package(self.package)
        self.write_package(dict(self.contents, **{"../bad.txt": b"invalid"}))
        with self.assertRaises(ValueError):
            inspect_package(self.package)

    def test_stale_or_fake_expected_checksum_is_rejected(self):
        self.write_package(self.contents)
        with self.assertRaisesRegex(ValueError, "PACKAGE_SHA256_MISMATCH"):
            inspect_package(self.package, expected_sha256="a" * 64)
        with self.assertRaisesRegex(ValueError, "INVALID_EXPECTED_SHA256"):
            inspect_package(self.package, expected_sha256="invalid")

    def test_same_size_replacement_cannot_mix_archive_and_member_digests(self):
        other = self.package.with_name("replacement.zip")
        alternate = dict(self.contents)
        alternate["README.txt"] = b"R" * len(self.contents["README.txt"])
        for path, contents in ((self.package, self.contents), (other, alternate)):
            with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:
                for name, data in contents.items():
                    z.writestr(name, data)
        self.assertEqual(self.package.stat().st_size, other.stat().st_size)
        original = self.package.read_bytes()
        sha = hashlib.sha256(original).hexdigest()
        other_sha = hashlib.sha256(other.read_bytes()).hexdigest()
        self.assertNotEqual(sha, other_sha)
        real_zip = zipfile.ZipFile
        replaced = False
        blocked = False

        def replace_then_open(*args, **kwargs):
            nonlocal replaced, blocked
            try:
                other.replace(self.package)
                replaced = True
            except PermissionError:
                # An open Windows handle may prevent the rename itself.
                blocked = True
            return real_zip(*args, **kwargs)

        result = None
        with patch.object(integrity.zipfile, "ZipFile", side_effect=replace_then_open):
            try:
                result = inspect_package(self.package, expected_sha256=sha)
            except ValueError as exc:
                self.assertEqual(str(exc), "PACKAGE_CHANGED_DURING_INSPECTION")
        if replaced:
            self.assertIsNone(result, "mixed archive/member receipt produced")
            self.assertEqual(hashlib.sha256(self.package.read_bytes()).hexdigest(), other_sha)
        else:
            self.assertTrue(blocked, "replacement hook not reached")
            self.assertEqual(self.package.read_bytes(), original)
            self.assertEqual(result["archive_sha256"], sha)
            self.assertEqual(result["member_sha256"]["README.txt"],
                             hashlib.sha256(self.contents["README.txt"]).hexdigest())

    def test_growth_after_capture_does_not_produce_receipt(self):
        self.write_package(self.contents)
        original = self.package.read_bytes()
        sha = hashlib.sha256(original).hexdigest()
        real_zip = zipfile.ZipFile
        appended = False
        blocked = False

        def append_then_open(*args, **kwargs):
            nonlocal appended, blocked
            try:
                with self.package.open("ab") as f:
                    f.write(b"synthetic trailing bytes")
                appended = True
            except PermissionError:
                blocked = True
            return real_zip(*args, **kwargs)

        result = None
        with patch.object(integrity.zipfile, "ZipFile", side_effect=append_then_open):
            try:
                result = inspect_package(self.package, expected_sha256=sha)
            except ValueError as exc:
                self.assertEqual(str(exc), "PACKAGE_CHANGED_DURING_INSPECTION")
        if appended:
            self.assertIsNone(result, "receipt produced for changed package")
            self.assertGreater(self.package.stat().st_size, len(original))
        else:
            self.assertTrue(blocked, "growth hook not reached")
            self.assertEqual(self.package.read_bytes(), original)
            self.assertEqual(result["archive_sha256"], sha)

    def test_disk_spool_is_closed_and_receipt_matches_captured_bytes(self):
        self.write_package(self.contents)
        before = self.package.read_bytes()
        opened = []
        real_spool = integrity.tempfile.SpooledTemporaryFile

        def disk_spool(*args, **kwargs):
            kwargs["max_size"] = 1
            f = real_spool(*args, **kwargs)
            opened.append(f)
            return f

        with patch.object(integrity.tempfile, "SpooledTemporaryFile", side_effect=disk_spool):
            result = inspect_package(self.package, expected_sha256=hashlib.sha256(before).hexdigest())
        self.assertEqual(len(opened), 1)
        self.assertTrue(opened[0]._rolled)
        self.assertTrue(opened[0].closed)
        self.assertEqual(self.package.read_bytes(), before)
        self.assertEqual(result["member_sha256"],
                         {k: hashlib.sha256(v).hexdigest() for k, v in self.contents.items()})
        self.assertEqual(result["release_decision"], "HOLD")

    def test_size_boundary_remains_fail_closed(self):
        self.write_package(self.contents)
        size = self.package.stat().st_size
        with patch.object(integrity, "MAX_PACKAGE_BYTES", size):
            self.assertEqual(inspect_package(self.package)["release_decision"], "HOLD")
        with patch.object(integrity, "MAX_PACKAGE_BYTES", size - 1):
            with self.assertRaisesRegex(ValueError, "INVALID_PACKAGE_SIZE_OR_PATH"):
                inspect_package(self.package)


def load_tests(loader, tests, pattern):
    if pattern is None:
        from test_distribution_integrity_output import OutputSafety
        tests.addTests(loader.loadTestsFromTestCase(OutputSafety))
    return tests


if __name__ == "__main__":
    unittest.main(verbosity=2)
