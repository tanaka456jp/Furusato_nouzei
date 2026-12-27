"""Synthetic edit submissions: no shared overwrite; no Win/Excel claim on POSIX."""
import csv
from concurrent.futures import ThreadPoolExecutor
import errno
import io
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import batch_manual_edit as editor
from bulk_salary_only import pack_editor_source, write_batch_bridge


class BatchEditPublishTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.dest = self.root / "out.tsv"

    def source(self, name, insurance):
        record = {"year": 2026, "format": "PDF_TEXT", "warnings": [],
                  "municipality_hint": {"class": "STANDARD"},
                  "fields": {"salary_gross": 7000000, "salary_reference": 5200000,
                             "social_insurance": insurance, "income_tax_withheld": 284300}}
        path = self.root / name
        with path.open("x", encoding="ascii", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=editor.INPUT_COLUMNS, delimiter="\t",
                                    lineterminator="\n")
            writer.writeheader()
            writer.writerow({"PAGE": 1, "RECIPIENT_NAME_HEX": "",
                             **pack_editor_source(record, 2026)})
        return path

    def test_simultaneous_edits_one_complete_winner(self):
        # Synchronize after each fully staged payload has flushed. Do not fake
        # the final filesystem operation, destination contents or return codes.
        inputs = [self.source("edit-a", 1000000), self.source("edit-b", 1100000)]
        expected = []
        for i, src in enumerate(inputs):
            control = self.root / ("control-" + str(i))
            self.assertEqual(editor.recalculate_file(src, control), 1)
            expected.append(control.read_bytes())
        self.assertNotEqual(*expected)
        both = threading.Barrier(2, timeout=10)
        fsync = os.fsync
        def synced(fd):
            fsync(fd)
            both.wait()
        def submit(src):
            try:
                return editor.recalculate_file(src, self.dest)
            except (FileExistsError, ValueError) as exc:
                if isinstance(exc, ValueError) and str(exc) != "EDIT_FILES_INVALID":
                    raise
                return "DESTINATION_EXISTS"
        before = [p.read_bytes() for p in inputs]
        with patch.object(os, "fsync", side_effect=synced), ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(submit, inputs))
        self.assertCountEqual(outcomes, [1, "DESTINATION_EXISTS"])
        self.assertEqual(self.dest.read_bytes(), expected[outcomes.index(1)])
        self.assertEqual([p.read_bytes() for p in inputs], before)
        self.assertFalse(list(self.root.glob(".furusato_batch_*")))

    def test_normal_recalculation_and_existing_output(self):
        p = self.source("edit", 1000000)
        self.assertEqual(editor.recalculate_file(p, self.dest), 1)
        raw = self.dest.read_bytes()
        row, = csv.DictReader(io.StringIO(raw.decode("ascii")), delimiter="\t")
        self.assertEqual((row["STATUS"],row["TOTAL_DEDUCTIONS"]), ("PROVISIONAL","1670000"))
        with self.assertRaisesRegex(ValueError, "EDIT_FILES_INVALID"):
            editor.recalculate_file(p, self.dest)
        self.assertEqual(self.dest.read_bytes(), raw)
        self.assertFalse(list(self.root.glob(".furusato_batch_*")))

    def test_publication_error_does_not_fall_back_to_replace(self):
        p = self.source("edit", 1000000)
        operation = "rename" if os.name == "nt" else "link"
        with patch.object(os, operation, side_effect=OSError(errno.EACCES, "simulated denial")), \
                self.assertRaises(OSError):
            editor.recalculate_file(p, self.dest)
        self.assertFalse(self.dest.exists())
        self.assertEqual(list(self.root.iterdir()), [p])

    def test_ordinary_batch_bridge_still_replaces(self):
        self.dest.write_bytes(b"previous complete import")
        write_batch_bridge([{"PAGE":1, "STATUS":"HOLD", "REASON":"PAGE_READ_ERROR"}],self.dest)
        row, = csv.DictReader(io.StringIO(self.dest.read_text("ascii")),delimiter="\t")
        self.assertEqual((row["PAGE"],row["STATUS"]),("1","HOLD"))

    def test_validation_failure_never_publishes(self):
        p = self.source("edit", 1000000)
        p.write_bytes(p.read_bytes() + b"bad\trow\n")
        with self.assertRaisesRegex(ValueError, "EDIT_ROW_COLUMNS_INVALID"):
            editor.recalculate_file(p, self.dest)
        self.assertEqual(list(self.root.iterdir()), [p])

if __name__ == "__main__":
    unittest.main()
