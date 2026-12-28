"""Actual synthetic PDFium source-isolation tests; no real forms or data."""
import os
import stat
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import bulk_salary_only as batch
import withholding_reader as reader


class BatchPdfSnapshotTests(unittest.TestCase):
    def setUp(self):
        try:
            import fitz
            import pypdfium2
        except ImportError as exc:
            self.skipTest("Unavailable synthetic PDF fixture writer/runtime")
        self.fitz = fitz
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.source = self.root / "synthetic.pdf"
        self.first = (5_000_000, 7_000_000, 9_000_000)
        self.other = (2_000_000, 3_000_000, 4_000_000)
        self.original_bytes = self.pdf(self.first)
        self.other_bytes = self.pdf(self.other)
        self.source.write_bytes(self.original_bytes)

    def pdf(self, salaries):
        with self.fitz.open() as doc:
            for gross in salaries:
                page = doc.new_page()
                if gross is None:
                    continue
                page.insert_text((40,30), "G04 " + format(gross, ","))
                page.insert_text((40,55), "G08 0")
                page.insert_text((40,80), "G26 1,000,000")
                page.insert_text((40,120), "SYNTHETIC DOCUMENT FOR PAGE ISOLATION")
            return doc.tobytes()

    def run_with_mutation(self, target, mode):
        self.source.write_bytes(self.original_bytes)
        baseline = batch.all_page_rows(self.source, target)
        self.assertEqual([r["SALARY_GROSS"] for r in baseline], list(self.first))
        initial_count, initial_extract = reader.pdf_page_count, reader.extract
        count_calls, read_calls = 0, 0

        def alter():
            if mode in ("replace_after_count", "replace_after_first"):
                replacement = self.root / "replacement.pdf"
                replacement.write_bytes(self.other_bytes)
                os.replace(replacement, self.source)
            elif mode == "remove_after_count":
                self.source.unlink()
            elif mode == "rewrite_after_first":
                self.source.write_bytes(self.other_bytes)

        def count(*args, **kwargs):
            nonlocal count_calls
            count_calls += 1
            result = initial_count(*args, **kwargs)
            if mode.endswith("after_count"):
                alter()
            return result

        def extract(*args, **kwargs):
            nonlocal read_calls
            read_calls += 1
            result = initial_extract(*args, **kwargs)
            if read_calls == 1 and mode.endswith("after_first"):
                alter()
            return result

        with patch.object(reader, "pdf_page_count", side_effect=count), \
                patch.object(reader, "extract", side_effect=extract):
            rows = batch.all_page_rows(self.source, target)
        self.assertEqual((count_calls, read_calls), (1, 3))
        self.assertEqual(rows, baseline)
        self.assertEqual([r["PAGE"] for r in rows], [1,2,3])
        if mode == "remove_after_count":
            self.assertFalse(self.source.exists())
        else:
            self.assertEqual(self.source.read_bytes(), self.other_bytes)
        self.assertFalse((self.root / "replacement.pdf").exists())

    def test_replace_after_first(self):
        for target in (None, 2026):
            with self.subTest(target=target):
                self.run_with_mutation(target, "replace_after_first")

    def test_replace_after_count(self):
        for target in (None, 2026):
            with self.subTest(target=target):
                self.run_with_mutation(target, "replace_after_count")

    def test_rewrite_and_remove(self):
        for target in (None, 2026):
            for mode in ("rewrite_after_first", "remove_after_count"):
                with self.subTest(target=target, mode=mode):
                    self.run_with_mutation(target, mode)

    def test_stable_document_and_blank_sibling(self):
        self.source.write_bytes(self.pdf((self.first[0], None, self.first[2])))
        original = self.source.read_bytes()
        expected_gross = [self.first[0], "", self.first[2]]
        rows = batch.all_page_rows(self.source, 2026)
        self.assertEqual([r["SALARY_GROSS"] for r in rows], expected_gross)
        self.assertEqual(rows[1]["STATUS"], "HOLD")
        self.assertEqual(self.source.read_bytes(), original)
        self.assertEqual(list(self.root.iterdir()), [self.source])

    def test_read_once_and_bounds(self):
        snapshot = reader.PdfBatchSnapshot(self.source)
        self.assertEqual(snapshot.read(), self.original_bytes)
        self.assertIs(snapshot.read(), snapshot.read())
        self.source.write_bytes(self.other_bytes)
        self.assertEqual(snapshot.read(), self.original_bytes)
        with self.assertRaisesRegex(ValueError, "snapshot source mismatch"):
            reader.pdf_page_count(self.root / "different.pdf", pdf_snapshot=snapshot)
        self.source.write_bytes(b"")
        with self.assertRaisesRegex(ValueError, "regular PDF"):
            reader.PdfBatchSnapshot(self.source).read()
        with self.source.open("wb") as handle:
            handle.truncate(reader.PdfBatchSnapshot.LIMIT + 1)
        with self.assertRaisesRegex(ValueError, "regular PDF"):
            reader.PdfBatchSnapshot(self.source).read()

    def test_detect_regular_file_changed_during_capture(self):
        before = self.source.stat()
        attrs = ("st_dev","st_ino","st_mode","st_size","st_mtime_ns","st_ctime_ns")
        altered = {a:getattr(before,a) for a in attrs}
        altered["st_mtime_ns"] += 1
        snapshot = reader.PdfBatchSnapshot(self.source)
        with patch.object(reader.os, "fstat", side_effect=[before,SimpleNamespace(**altered)]):
            with self.assertRaisesRegex(ValueError, "changed during capture"):
                snapshot.read()
        self.assertEqual(self.source.read_bytes(), self.original_bytes)
        self.assertEqual(snapshot.read(), self.original_bytes)


    def test_path_replaced_between_stat_and_open(self):
        replacement = self.root / "replacement.pdf"
        replacement.write_bytes(self.other_bytes)
        original_stat = Path.stat
        switched = False
        def swapping_stat(path, *args, **kwargs):
            nonlocal switched
            result = original_stat(path, *args, **kwargs)
            if path == self.source and not switched:
                switched = True
                os.replace(replacement, self.source)
            return result
        snapshot = reader.PdfBatchSnapshot(self.source)
        with patch.object(Path, "stat", swapping_stat), \
                patch.object(reader.os, "fdopen", wraps=os.fdopen) as fdopen:
            with self.assertRaisesRegex(ValueError, "changed during capture"):
                snapshot.read()
            fdopen.assert_not_called()
        self.assertTrue(switched)
        self.assertIsNone(snapshot._data)
        self.assertEqual(self.source.read_bytes(), self.other_bytes)

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "mkfifo")
                         and hasattr(os, "O_NONBLOCK"), "POSIX FIFO test")
    def test_fifo_substitution_cannot_wait_for_writer(self):
        replacement = self.root / "replacement.fifo"
        os.mkfifo(replacement)
        original_open = os.open
        original_stat = Path.stat
        opened = []
        switched = False

        def swapping_stat(path, *args, **kwargs):
            nonlocal switched
            result = original_stat(path, *args, **kwargs)
            if path == self.source and not switched:
                switched = True
                os.replace(replacement, self.source)
            return result

        def nonblocking_open(path, flags, *args, **kwargs):
            if Path(path) == self.source:
                # Never hang this test on a regression. Assert the effective
                # nonblocking flag before opening the genuine writerless FIFO.
                self.assertTrue(flags & os.O_NONBLOCK)
                fd = original_open(path, flags, *args, **kwargs)
                opened.append(fd)
                return fd
            return original_open(path, flags, *args, **kwargs)

        snapshot = reader.PdfBatchSnapshot(self.source)
        with patch.object(Path, "stat", swapping_stat), \
                patch.object(reader.os, "open", side_effect=nonblocking_open), \
                patch.object(reader.os, "fdopen", wraps=os.fdopen) as fdopen:
            with self.assertRaisesRegex(ValueError, "changed during capture"):
                snapshot.read()
            fdopen.assert_not_called()
        self.assertTrue(switched)
        self.assertTrue(stat.S_ISFIFO(self.source.stat().st_mode))
        self.assertEqual(len(opened), 1)
        with self.assertRaises(OSError):
            os.fstat(opened[0])  # Rejected descriptor must already be closed.
        self.assertIsNone(snapshot._data)

if __name__ == "__main__":
    unittest.main()
