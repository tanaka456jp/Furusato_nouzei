"""Synthetic wire-level regression. No private PDF, Excel or tax acceptance."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import EDIT_COLUMNS, all_page_rows, write_batch_bridge
from test_source_salary_high_adjustment import make
from withholding_reader import finish


class UnreadEditPlaceholderTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    @staticmethod
    def contents(path):
        with path.open(encoding="ascii", newline="") as stream:
            reader = csv.DictReader(stream, delimiter="\t")
            assert len(reader.fieldnames) == 55
            return list(reader)

    def export(self, rows, path):
        with path.open("w", encoding="ascii", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=INPUT_COLUMNS, delimiter="\t",
                                    lineterminator="\n", extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)

    def test_page_failure_and_guarded_row_survive_two_edits_with_healthy_neighbors(self):
        def data(**changes):
            clean = make(2026, 9_000_000, 0)
            return finish(2026, {**clean["fields"], **changes}, "STRUCTURED_JSON")

        with patch("withholding_reader.pdf_page_count", return_value=4), \
             patch("withholding_reader.extract", side_effect=[
                 data(), ValueError("synthetic unread"), data(life_deduction_reference=5000), data()]):
            initial = all_page_rows(Path("synthetic.pdf"), 2026)
        wire = self.root / "initial.tsv"
        write_batch_bridge(initial, wire)
        original = self.contents(wire)
        self.assertEqual(original[1]["REASON"], "PAGE_READ_ERROR")
        self.assertTrue(all(original[1][k] == "" for k in INPUT_COLUMNS if k != "PAGE"))
        self.assertIn("INVALID_EDITOR_ORIG_GUARD_V1", original[2]["EDIT_WARNINGS"])
        standalone = [{**original[0], "PAGE": 1}]
        self.export(standalone, self.root / "control.in")
        recalculate_file(self.root / "control.in", self.root / "control.out")
        expected = self.contents(self.root / "control.out")[0]
        rows = original
        for round_no in (1, 2):
            ip, op = self.root / f"{round_no}.in", self.root / f"{round_no}.out"
            self.export(rows, ip)
            self.assertEqual(recalculate_file(ip, op), 4)
            rows = self.contents(op)
            self.assertEqual(rows[0], expected)
            self.assertEqual(rows[3], {**expected, "PAGE": "4"})
            self.assertEqual(rows[2]["STATUS"], "HOLD")
            self.assertEqual(rows[2]["REASON"], "MORTGAGE_LIFE_PREMIUM_REVIEW")
            self.assertEqual(rows[2]["EDIT_WARNINGS"], original[2]["EDIT_WARNINGS"])
            self.assertEqual(rows[2]["REFERENCE_LIMIT"], "")
            # Cannot infer why a wire row is empty, or impute a name or zero.
            self.assertEqual({k:v for k,v in rows[1].items() if v != ""},
                             {"PAGE":"2","STATUS":"HOLD","REASON":"EDIT_INPUT_REVIEW_REQUIRED"})

    def test_near_match_or_invalid_page_preserves_existing_whole_file_rejection(self):
        # One populated field (including an original-source guard or a literal 0)
        # is NOT the unread placeholder. All malformed near-matches still reject
        # the entire edit before publishing an apparently valid prefix.
        for key in INPUT_COLUMNS:
            if key == "PAGE":
                value, error = "2", "EDIT_PAGE_ORDER_INVALID"
            elif key == "EDIT_WARNINGS":
                value, error = "INVALID_EDITOR_ORIG_GUARD_V1", "EDIT_YEAR_INVALID"
            elif key == "RECIPIENT_NAME_HEX":
                value, error = "75304E2D", "EDIT_YEAR_INVALID"
            else:
                value, error = ("2026" if key.endswith("YEAR") else "0"), "EDIT_YEAR_INVALID"
            with self.subTest(key=key):
                row = dict.fromkeys(INPUT_COLUMNS, "")
                row["PAGE"] = "1"
                row[key] = value
                ip, op = self.root / "near.in", self.root / "never.out"
                self.export([row], ip)
                with self.assertRaisesRegex(ValueError, error):
                    recalculate_file(ip, op)
                self.assertFalse(op.exists())


if __name__ == "__main__":
    unittest.main()
