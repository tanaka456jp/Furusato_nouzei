"""Synthetic tests for the exact-head CI receipt, never actual taxpayer data."""
import hashlib
import io
import json
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo, ZIP_STORED, ZIP_DEFLATED, ZIP_BZIP2, ZIP_LZMA

from record_ci_acceptance import JOBS, evaluate, digest_file

HEAD = "a" * 40
JOBS_OK = {job: "success" for job in JOBS}
BOOK = b"anonymous-synthetic-xlsm-bytes"
READER = b"anonymous-synthetic-reader"
README = ("# 次期版 ReadyToUse 実機検証用 — 正式配布HOLD\n"
          "対象開発コミット：" + HEAD + "\n").encode("utf-8")
MARKER = b"REVIEW BUILD - NOT FOR PUBLIC DISTRIBUTION\n"


def sha(data):
    return hashlib.sha256(data).hexdigest()


class CiAcceptanceReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.archive = Path(self.tmp.name) / "synthetic-review.zip"
        with ZipFile(self.archive, "w", ZIP_DEFLATED) as zipped:
            zipped.writestr("Furusato_nouzei.xlsm", BOOK)
            zipped.writestr("FurusatoDocumentReader.exe", READER)
            zipped.writestr("README.txt", README)
            zipped.writestr("NOT_FOR_PUBLIC_RELEASE.txt", MARKER)
        self.report = {
            "schema": "furusato-ready-to-use-review/v1",
            "head_sha": HEAD,
            "package_class": "SYNTHETIC_CI_REVIEW_ONLY",
            "release_decision": "HOLD",
            "signing_state": "NOT_VERIFIED",
            "accepted_workbook_sha256": sha(BOOK),
            "reader_sha256": sha(READER),
            "review_readme_sha256": sha(README),
            "ready_to_use_review_sha256": digest_file(self.archive),
        }

    def run_gate(self, jobs=None, report=None, head=HEAD):
        return evaluate(
            head, 44000000000, JOBS_OK if jobs is None else jobs,
            self.report if report is None else report, self.archive,
        )

    def test_matching_archive_is_ci_pass_but_release_hold(self):
        result = self.run_gate()
        self.assertEqual(result["ci_exact_head_gate"], "PASS")
        self.assertEqual(result["release_decision"], "HOLD")
        self.assertEqual(result["head_sha"], HEAD)
        self.assertTrue(result["review_only"])
        self.assertEqual(result["accepted_workbook_sha256"], sha(BOOK))

    def test_all_four_success_are_mandatory(self):
        for key in JOBS:
            for status in ("failure", "skipped", "cancelled", "pending"):
                with self.subTest(key=key, status=status):
                    jobs = dict(JOBS_OK, **{key: status})
                    with self.assertRaisesRegex(ValueError, "PREREQUISITE"):
                        self.run_gate(jobs=jobs)

    def test_wrong_head_and_run_rejected(self):
        with self.assertRaisesRegex(ValueError, "INVALID_HEAD"):
            self.run_gate(head="invalid")
        with self.assertRaisesRegex(ValueError, "PROVENANCE"):
            self.run_gate(head="b" * 40)
        with self.assertRaisesRegex(ValueError, "INVALID_RUN"):
            evaluate(HEAD, 0, JOBS_OK, self.report, self.archive)

    def test_forged_report_status_and_checksums_rejected(self):
        for key, value in (
            ("release_decision", "APPROVED"),
            ("signing_state", "VALID"),
            ("package_class", "SIGNED_RELEASE"),
            ("accepted_workbook_sha256", "f" * 64),
            ("reader_sha256", "f" * 64),
            ("review_readme_sha256", "f" * 64),
            ("ready_to_use_review_sha256", "f" * 64),
        ):
            with self.subTest(key=key):
                data = dict(self.report, **{key: value})
                with self.assertRaises(ValueError):
                    self.run_gate(report=data)

    def test_archive_snapshot_survives_source_becoming_unavailable_after_copy(self):
        # The inspected archive must be the same sealed snapshot already hashed.
        # Use only the temporary synthetic fixture.
        source_handles = []
        real_open = Path.open

        def track_source(path, *args, **kwargs):
            handle = real_open(path, *args, **kwargs)
            if path == self.archive:
                source_handles.append(handle)
            return handle

        def open_after_source_removed(source):
            # POSIX permits unlinking open files; assert the Windows contract everywhere.
            self.assertEqual(len(source_handles), 1)
            self.assertTrue(source_handles[0].closed, "source still open during ZIP inspection")
            self.archive.unlink()
            return ZipFile(source)

        with patch.object(Path, "open", new=track_source), \
                patch("record_ci_acceptance.ZipFile", side_effect=open_after_source_removed):
            result = self.run_gate()
        self.assertFalse(self.archive.exists())
        self.assertEqual(result["review_zip_sha256"], self.report["ready_to_use_review_sha256"])
        self.assertEqual(result["release_decision"], "HOLD")

    def test_tampered_archive_rejected(self):
        with self.archive.open("ab") as output:
            output.write(b"post-packaging-tamper")
        with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_SHA256_MISMATCH"):
            self.run_gate()

    def test_extra_member_rejected(self):
        with ZipFile(self.archive, "a") as zipped:
            zipped.writestr("extra-secret.txt", b"must not enter CI output")
        report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
        with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_MEMBERS_INVALID"):
            self.run_gate(report=report)

    def test_duplicate_member_rejected(self):
        # Keep the filenames' set unchanged; only the number of entries differs.
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Duplicate name:", category=UserWarning)
            with ZipFile(self.archive, "a") as zipped:
                zipped.writestr("README.txt", README)
        report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
        with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_MEMBERS_INVALID"):
            self.run_gate(report=report)

    def test_review_members_are_regular_files_on_supported_zip_methods(self):
        files = {"Furusato_nouzei.xlsm": BOOK, "FurusatoDocumentReader.exe": READER,
                 "README.txt": README, "NOT_FOR_PUBLIC_RELEASE.txt": MARKER}
        def make(target, mode, flags, method, dos=False):
            with ZipFile(self.archive, "w") as zipped:
                for name, raw in files.items():
                    info = ZipInfo(name)
                    info.create_system = 0 if dos else 3
                    info.external_attr = ((mode | 0o644) << 16 if mode else 0) | flags if name == target else (stat.S_IFREG | 0o644) << 16
                    info.compress_type = method if name == target else ZIP_DEFLATED
                    zipped.writestr(info, raw)
            return dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
        for target in files:
            for mode, flags, method in (
                    (stat.S_IFLNK, 0, ZIP_DEFLATED),
                    (stat.S_IFIFO, 0, ZIP_DEFLATED),
                    (stat.S_IFSOCK, 0, ZIP_DEFLATED),
                    (stat.S_IFBLK, 0, ZIP_DEFLATED),
                    (stat.S_IFCHR, 0, ZIP_DEFLATED),
                    (stat.S_IFDIR, 0, ZIP_DEFLATED),
                    (stat.S_IFREG, 0x400, ZIP_DEFLATED),
                    (stat.S_IFREG, 0x10, ZIP_DEFLATED),
                    (stat.S_IFREG, 0, ZIP_BZIP2),
                    (stat.S_IFREG, 0, ZIP_LZMA)):
                with self.subTest(target=target, mode=mode, flags=flags, method=method):
                    report = make(target, mode, flags, method)
                    before = self.archive.read_bytes()
                    with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_MEMBERS_INVALID"):
                        self.run_gate(report=report)
                    self.assertEqual(self.archive.read_bytes(), before)
            for method in (ZIP_STORED, ZIP_DEFLATED):
                for mode, flags, dos in ((stat.S_IFREG, 0, False), (0, 0x20, True), (0, 0x01, True)):
                    with self.subTest(target=target, method=method, mode=mode, dos=dos):
                        report = make(target, mode, flags, method, dos)
                        self.assertEqual(self.run_gate(report=report)["release_decision"], "HOLD")

    def test_member_nul_alias_is_not_a_regular_expected_name(self):
        files = {"Furusato_nouzei.xlsm": BOOK, "FurusatoDocumentReader.exe": READER,
                 "README.txt": README, "NOT_FOR_PUBLIC_RELEASE.txt": MARKER}
        for target in files:
            with self.subTest(target=target):
                # Inject NUL in the real local and central names without
                # changing sizes/offsets. ZipFile truncates its public filename.
                with ZipFile(self.archive, "w", ZIP_STORED) as zipped:
                    for name, raw in files.items():
                        zipped.writestr(name+"~alias" if name==target else name, raw)
                original = self.archive.read_bytes()
                needle = (target+"~alias").encode("ascii")
                self.assertEqual(original.count(needle), 2)
                altered = original.replace(needle, target.encode("ascii")+b"\x00alias")
                self.archive.write_bytes(altered)
                with ZipFile(self.archive) as zipped:
                    item = zipped.getinfo(target)
                    self.assertEqual(item.filename, target)
                    self.assertNotEqual(item.orig_filename, target)
                    self.assertEqual(zipped.read(item), files[target])
                report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
                with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_MEMBERS_INVALID"):
                    self.run_gate(report=report)
                self.assertEqual(self.archive.read_bytes(), altered)

    def test_local_header_disagrees_with_central_directory(self):
        original = self.archive.read_bytes()
        with ZipFile(self.archive) as zipped:
            entries = [(item.filename, item.header_offset) for item in zipped.infolist()]
        for name, offset in entries:
            for field, code, position, value in (
                    ("encryption", "<H", 6, 1), ("method", "<H", 8, ZIP_STORED),
                    ("CRC", "<I", 14, 1), ("compressed-size", "<I", 18, 1),
                    ("file-size", "<I", 22, 1)):
                with self.subTest(member=name, field=field):
                    altered = bytearray(original)
                    struct.pack_into(code, altered, offset+position, value)
                    self.archive.write_bytes(altered)
                    report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
                    with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_LOCAL_HEADER_MISMATCH"):
                        self.run_gate(report=report)
                    self.assertEqual(self.archive.read_bytes(), bytes(altered))

    def test_valid_streaming_zip_data_descriptor_is_not_rejected(self):
        class NoSeek(io.BytesIO):
            def seek(self, *_args):
                raise OSError("stream has no seek")
        data = NoSeek()
        with ZipFile(data, "w", ZIP_DEFLATED) as zipped:
            for name, raw in (("Furusato_nouzei.xlsm", BOOK),
                              ("FurusatoDocumentReader.exe", READER),
                              ("README.txt", README),
                              ("NOT_FOR_PUBLIC_RELEASE.txt", MARKER)):
                zipped.writestr(name, raw)
        payload = data.getvalue()
        self.archive.write_bytes(payload)
        with ZipFile(self.archive) as zipped:
            self.assertTrue(all(item.flag_bits & 8 for item in zipped.infolist()))
        report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
        self.assertEqual(self.run_gate(report=report)["release_decision"], "HOLD")
        self.assertEqual(self.archive.read_bytes(), payload)

    def test_descriptor_fields_are_checked_for_all_members(self):
        class NoSeek(io.BytesIO):
            def seek(self, *_args):
                raise OSError("stream has no seek")
        files = (("Furusato_nouzei.xlsm", BOOK),
                 ("FurusatoDocumentReader.exe", READER),
                 ("README.txt", README),
                 ("NOT_FOR_PUBLIC_RELEASE.txt", MARKER))
        for method in (ZIP_STORED, ZIP_DEFLATED):
            stream = NoSeek()
            with ZipFile(stream, "w", method) as zipped:
                for name, raw in files:
                    zipped.writestr(name, raw)
            original = stream.getvalue()
            self.archive.write_bytes(original)
            with ZipFile(self.archive) as zipped:
                entries = list(zipped.infolist())
                cd = zipped.start_dir
            self.assertEqual(self.run_gate(report=dict(self.report,
                ready_to_use_review_sha256=digest_file(self.archive)))["release_decision"], "HOLD")
            positions = []
            for item in entries:
                nlen, elen = struct.unpack_from("<HH", original, item.header_offset+26)
                descriptor = item.header_offset+30+nlen+elen+item.compress_size
                positions.append(descriptor)
                self.assertEqual(original[descriptor:descriptor+4], b"PK\x07\x08")
                for field, offset in (("signature", 0), ("CRC", 4), ("packed-size", 8), ("size", 12)):
                    with self.subTest(name=item.filename, method=method, field=field):
                        altered = bytearray(original)
                        altered[descriptor+offset] ^= 1
                        self.archive.write_bytes(altered)
                        # Verify that central metadata alone still authenticates
                        # content, hence this really is a descriptor-only fault.
                        with ZipFile(self.archive) as zipped:
                            self.assertIsNone(zipped.testzip())
                        report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
                        with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_LOCAL_HEADER_MISMATCH"):
                            self.run_gate(report=report)
                        self.assertEqual(self.archive.read_bytes(), bytes(altered))

            # A ZIP descriptor signature is optional. Produce a valid unsigned
            # archive by removing each signature and updating central offsets.
            unsigned = bytearray(original)
            for pos in sorted(positions, reverse=True):
                del unsigned[pos:pos+4]
            new_cd = cd-4*len(positions)
            pos = new_cd
            for item in entries:
                self.assertEqual(unsigned[pos:pos+4], b"PK\x01\x02")
                shift = 4*sum(p < item.header_offset for p in positions)
                struct.pack_into("<I", unsigned, pos+42, item.header_offset-shift)
                nlen, elen, clen = struct.unpack_from("<HHH", unsigned, pos+28)
                pos += 46+nlen+elen+clen
            self.assertEqual(unsigned[pos:pos+4], b"PK\x05\x06")
            struct.pack_into("<I", unsigned, pos+16, new_cd)
            self.archive.write_bytes(unsigned)
            with ZipFile(self.archive) as zipped:
                self.assertIsNone(zipped.testzip())
                unsigned_entries = list(zipped.infolist())
            result = self.run_gate(report=dict(self.report, ready_to_use_review_sha256=digest_file(self.archive)))
            self.assertEqual(result["release_decision"], "HOLD")
            for item in unsigned_entries:
                nlen, elen = struct.unpack_from("<HH", unsigned, item.header_offset+26)
                descriptor = item.header_offset+30+nlen+elen+item.compress_size
                for offset in (0,4,8):
                    with self.subTest(name=item.filename, method=method, unsigned_offset=offset):
                        altered = bytearray(unsigned)
                        altered[descriptor+offset] ^= 1
                        self.archive.write_bytes(altered)
                        with ZipFile(self.archive) as zipped:
                            self.assertIsNone(zipped.testzip())
                        report = dict(self.report, ready_to_use_review_sha256=digest_file(self.archive))
                        with self.assertRaisesRegex(ValueError, "REVIEW_ZIP_LOCAL_HEADER_MISMATCH"):
                            self.run_gate(report=report)
                        self.assertEqual(self.archive.read_bytes(), bytes(altered))

    def invoke_cli(self, output, excel_status="success", review_text=None):
        review = self.archive.with_suffix(".json")
        review.write_text(json.dumps(self.report) if review_text is None else review_text,
                          encoding="utf-8")
        return subprocess.run([
            sys.executable, str(Path(__file__).with_name("record_ci_acceptance.py")),
            "--head-sha", HEAD, "--run-id", "44000000000",
            "--static", "success", "--windows-compat", "success",
            "--excel", excel_status, "--document-reader", "success",
            "--review", str(review), "--archive", str(self.archive),
            "--output", str(output),
        ], capture_output=True, text=True, timeout=20)

    def test_cli_duplicate_review_field_does_not_create_receipt(self):
        output = self.archive.with_name("receipt.json")
        conflicting = '{"release_decision":"NOT_REVIEWED",' + json.dumps(self.report)[1:]
        result = self.invoke_cli(output, review_text=conflicting)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("DUPLICATE_REVIEW_JSON_FIELD", result.stderr)
        self.assertFalse(output.exists())

    def test_cli_failed_excel_job_does_not_create_receipt(self):
        output = self.archive.with_name("receipt.json")
        result = self.invoke_cli(output, excel_status="failure")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("PREREQUISITE_CI_JOB_NOT_SUCCESS", result.stderr)
        self.assertFalse(output.exists())

    def test_cli_synthetic_receipt_stays_on_release_hold_and_is_not_overwritten(self):
        output = self.archive.with_name("receipt.json")
        result = self.invoke_cli(output)
        self.assertEqual(result.returncode, 0, result.stderr)
        before = output.read_bytes()
        receipt = json.loads(before)
        self.assertEqual(receipt["head_sha"], HEAD)
        self.assertEqual(receipt["release_decision"], "HOLD")
        self.assertEqual(receipt["physical_and_tax_review"], "NOT_VERIFIED")
        self.assertEqual(receipt["macro_and_executable_signature"], "NOT_VERIFIED")
        result = self.invoke_cli(output)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("REFUSE_TO_OVERWRITE_CI_EVIDENCE", result.stderr)
        self.assertEqual(output.read_bytes(), before)

    def test_missing_review_warning_rejected(self):
        with ZipFile(self.archive, "w", ZIP_DEFLATED) as zipped:
            zipped.writestr("Furusato_nouzei.xlsm", BOOK)
            zipped.writestr("FurusatoDocumentReader.exe", READER)
            zipped.writestr("README.txt", b"unsafe: falsely called formal release")
            zipped.writestr("NOT_FOR_PUBLIC_RELEASE.txt", MARKER)
        report = dict(
            self.report,
            ready_to_use_review_sha256=digest_file(self.archive),
            review_readme_sha256=sha(b"unsafe: falsely called formal release"),
        )
        with self.assertRaisesRegex(ValueError, "REVIEW_README_MISLEADING"):
            self.run_gate(report=report)


if __name__ == "__main__":
    unittest.main(verbosity=2)
