"""A new spouse veto must not replace an older guarded G06 failure."""
import csv
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from batch_manual_edit import INPUT_COLUMNS
from test_native_special_relative_diagnostic import read
from test_native_zero_spouse_reconciliation import SALARY

ROOT = Path(__file__).resolve().parent


class OriginalGuard(unittest.TestCase):
    def test_editing_spouse_does_not_erase_unexplained_source_deductions(self):
        import fitz
        with TemporaryDirectory() as tmp:
            stage = Path(tmp)
            pdf, first, edit, second = (stage / name for name in
                ("generated.pdf", "import.tsv", "edit.tsv", "result.tsv"))
            with fitz.open() as doc:
                page = doc.new_page(width=595, height=842)
                page.insert_font(fontname="CJK", fontbuffer=fitz.Font("cjk").buffer)
                page.insert_text((50, 25), "令和８年分 給与所得の源泉徴収票", fontname="CJK")
                for i, (tag, n) in enumerate((*SALARY, ("G43", 0))):
                    # G06 includes an unexplained 380,000 yen; neither G09 nor G13 is evidence.
                    n = {"G06": 1730000, "G08": 21900}.get(tag, n)
                    page.insert_text((50, 50 + 25*i), tag)
                    page.insert_text((110, 50 + 25*i), str(n))
                doc.save(pdf)
            def call(src, out, *args):
                subprocess.run([sys.executable, str(ROOT / "withholding_reader.py"), "--input",
                    str(src), "--output", str(out), *args], check=True, capture_output=True)
            call(pdf, first, "--batch-bridge", "--batch-target-year", "2026")
            [row] = read(first)
            self.assertEqual(row["STATUS"], "HOLD")
            self.assertIn("INVALID_EDITOR_ORIG_GUARD_V1", row["EDIT_WARNINGS"].split("|"))
            mutations = ({"EDIT_SPOUSE_INCOME_REFERENCE": ""},
                         {"EDIT_SPOUSE_DEDUCTION_REFERENCE": "0"},
                         {"EDIT_SPOUSE_INCOME_REFERENCE": "", "EDIT_SPOUSE_DEDUCTION_REFERENCE": "0"})
            with edit.open("x", encoding="ascii", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=INPUT_COLUMNS, delimiter="\t",
                                        lineterminator="\n", extrasaction="ignore")
                writer.writeheader()
                for i, change in enumerate(mutations, 1):
                    writer.writerow({**row, **change, "PAGE": i})
            call(edit, second, "--batch-recalculate")
            rows = read(second)
            self.assertEqual(len(rows), len(mutations))
            for result in rows:
                self.assertEqual((result["STATUS"], result["REFERENCE_LIMIT"]), ("HOLD", ""))


if __name__ == "__main__":
    unittest.main()
