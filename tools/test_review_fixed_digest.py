import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile
from package_ready_to_use_review import package_review, main, BOOK_NAME, READER_NAME


class FixedReviewDigestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)
        self.book = self.folder / BOOK_NAME
        self.book.write_bytes(b"A" * 120000)
        self.reader = self.folder / READER_NAME
        self.reader.write_bytes(b"MZ" + b"B" * 15000)
        self.acceptance = self.folder / "accepted.json"
        self.acceptance.write_text(json.dumps({"status": "PASS", "workbook_sha256": self.hash(self.book)}))
        self.guide = self.folder / "guide.txt"
        self.guide.write_text("synthetic")
        self.target = self.folder / "review.zip"

    @staticmethod
    def hash(path):
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def build(self):
        return package_review(self.book, self.reader, self.acceptance, self.guide, self.target, head_sha="a"*40)

    def assertNoStage(self):
        self.assertEqual(list(self.folder.glob(".review-zip-*")), [])

    def test_bound_workbook_replaced_before_copy(self):
        old = ZipFile.write
        def replace(z, filename, *args, **kwargs):
            if Path(filename) == self.book:
                self.book.write_bytes(b"C" * 120000)
            return old(z, filename, *args, **kwargs)
        with patch.object(ZipFile, "write", replace):
            with self.assertRaisesRegex(ValueError, "MEMBER_SHA256_MISMATCH"):
                self.build()
        self.assertFalse(self.target.exists())
        self.assertNoStage()

    def test_bound_reader_replaced_before_copy(self):
        old = ZipFile.write
        def replace(z, filename, *args, **kwargs):
            if Path(filename) == self.reader:
                self.reader.write_bytes(b"MZ" + b"D" * 15000)
            return old(z, filename, *args, **kwargs)
        with patch.object(ZipFile, "write", replace):
            with self.assertRaisesRegex(ValueError, "MEMBER_SHA256_MISMATCH"):
                self.build()
        self.assertFalse(self.target.exists())
        self.assertNoStage()

    def test_fixed_member_receipt_even_if_source_changes_after_copy(self):
        old = ZipFile.write
        accepted_book, accepted_reader = self.hash(self.book), self.hash(self.reader)
        def replace(z, filename, *args, **kwargs):
            result = old(z, filename, *args, **kwargs)
            if Path(filename) == self.book:
                self.book.write_bytes(b"X" * 120000)
            if Path(filename) == self.reader:
                self.reader.write_bytes(b"MZ" + b"Y" * 15000)
            return result
        with patch.object(ZipFile, "write", replace):
            report = self.build()
        with ZipFile(self.target) as z:
            self.assertEqual(hashlib.sha256(z.read(BOOK_NAME)).hexdigest(), accepted_book)
            self.assertEqual(hashlib.sha256(z.read(READER_NAME)).hexdigest(), accepted_reader)
        self.assertEqual(report["accepted_workbook_sha256"], accepted_book)
        self.assertEqual(report["reader_sha256"], accepted_reader)
        self.assertEqual(report["ready_to_use_review_sha256"], self.hash(self.target))
        self.assertEqual(report["release_decision"], "HOLD")
        self.assertNoStage()

    def test_existing_peer_wins_at_publication(self):
        old = os.link
        def claim(src, dst, *args, **kwargs):
            Path(dst).write_bytes(b"peer")
            return old(src, dst, *args, **kwargs)
        with patch("os.link", claim):
            with self.assertRaisesRegex(ValueError, "REFUSE_TO_OVERWRITE"):
                self.build()
        self.assertEqual(self.target.read_bytes(), b"peer")
        self.assertNoStage()

    def test_dangling_destination_link_preserved(self):
        self.target.symlink_to(self.folder/"absent")
        with self.assertRaisesRegex((ValueError,FileExistsError), "REFUSE_TO_OVERWRITE|File exists"):
            self.build()
        self.assertTrue(self.target.is_symlink())
        self.assertFalse((self.folder/"absent").exists())
        self.assertNoStage()

    def test_failed_copy_has_no_public_output(self):
        with patch.object(ZipFile, "write", side_effect=OSError("injected read failure")):
            with self.assertRaises(OSError):
                self.build()
        self.assertFalse(self.target.exists())
        self.assertNoStage()

    def test_unsupported_publication_fails_without_overwrite(self):
        with patch("os.link", side_effect=OSError("unsupported")):
            with self.assertRaises(OSError):
                self.build()
        self.assertFalse(self.target.exists())
        self.assertNoStage()

    def args(self, receipt):
        return ["--book",str(self.book),"--reader",str(self.reader),
                "--acceptance",str(self.acceptance),"--guide",str(self.guide),
                "--target",str(self.target),"--evidence",str(receipt),"--head-sha","a"*40]

    def test_cli_rejects_target_as_receipt_before_publication(self):
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name("package_ready_to_use_review.py")),
                               *self.args(self.target)], capture_output=True, text=True)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("INPUT_OUTPUT_PATH_COLLISION",proc.stderr)
        self.assertFalse(self.target.exists())

    def test_cli_distinct_receipt_tracks_exact_zip(self):
        receipt=self.folder/"report.json"
        proc = subprocess.run([sys.executable, str(Path(__file__).with_name("package_ready_to_use_review.py")),
                               *self.args(receipt)], capture_output=True, text=True)
        self.assertEqual(proc.returncode,0,proc.stderr)
        self.assertEqual(json.loads(receipt.read_text())["ready_to_use_review_sha256"],self.hash(self.target))
        self.assertIn("RELEASE_HOLD",proc.stdout)

    def test_cli_receipt_peer_wins_after_zip_publication(self):
        receipt=self.folder/"report.json"
        old=os.link
        def claim(src,dst,*args,**kwargs):
            if Path(dst)==receipt:
                receipt.write_bytes(b"peer")
            return old(src,dst,*args,**kwargs)
        with patch("sys.argv",["package_review",*self.args(receipt)]), patch("os.link",claim):
            with self.assertRaisesRegex(ValueError,"REFUSE_TO_OVERWRITE_EVIDENCE"):
                main()
        self.assertEqual(receipt.read_bytes(),b"peer")
        with ZipFile(self.target) as z:
            self.assertEqual(hashlib.sha256(z.read(BOOK_NAME)).hexdigest(),self.hash(self.book))
        self.assertEqual(list(self.folder.glob(".review-receipt-*")),[])

    def test_normal_exact_receipt_and_no_overwrite(self):
        report = self.build()
        self.assertEqual(report["ready_to_use_review_sha256"], self.hash(self.target))
        self.assertEqual(report["accepted_workbook_sha256"], self.hash(self.book))
        self.assertEqual(report["reader_sha256"], self.hash(self.reader))
        initial=self.target.read_bytes()
        with self.assertRaisesRegex(ValueError,"REFUSE_TO_OVERWRITE"):
            self.build()
        self.assertEqual(self.target.read_bytes(), initial)
        self.assertNoStage()


if __name__ == "__main__":
    unittest.main()
