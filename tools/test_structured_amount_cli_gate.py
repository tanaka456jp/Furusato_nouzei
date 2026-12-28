"""Actual local CLI publication boundaries for synthetic CSV/TSV tax input."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


class AmountCliGate(unittest.TestCase):
    def test_damaged_input_cannot_publish_automatic_limit(self):
        clean = {"salary_gross": 7000000, "salary_reference": 5200000,
                 "basic_reference": 670000, "social_insurance": 1000000,
                 "deductions_reference": 1670000, "income_tax_withheld": 284300}
        variants = (({}, "clean"), ({"salary_gross": "7000000\x1f"}, "REQUIRED_FIELDS_MISSING"),
                    ({"life_old": "0\x1c"}, "DOCUMENT_UNRELIABLE"),
                    ({'life_old"': "16700"}, "malformed_key"))
        for ext, delim in (("csv", ","), ("tsv", "\t")):
            for edited, expected in variants:
                with self.subTest(ext=ext, expected=expected), TemporaryDirectory() as tmp:
                    d = Path(tmp)
                    p, j, b = d / ("slip." + ext), d / "output.json", d / "bridge.tsv"
                    with p.open("w", newline="", encoding="utf-8") as f:
                        csv.writer(f, delimiter=delim).writerows([
                            ("field", "value"), ("year", "2026"), *(clean | edited).items()])
                    before = p.read_bytes()
                    cmd = [sys.executable, str(Path(__file__).with_name("withholding_reader.py")),
                           "--input", str(p), "--output", str(j), "--bridge", str(b),
                           "--auto-reference-year", "2026"]
                    r = subprocess.run(cmd, text=True, capture_output=True, timeout=30)
                    self.assertEqual(p.read_bytes(), before)
                    if expected == "malformed_key":
                        self.assertEqual(r.returncode, 2)
                        self.assertEqual(r.stderr.strip(), "READ_ERROR_ValueError")
                        self.assertFalse(j.exists())
                        self.assertFalse(b.exists())
                        continue
                    self.assertEqual(r.returncode, 0, r.stderr)
                    obj = json.loads(j.read_text(encoding="utf-8"))
                    ref = obj["automatic_reference"]
                    if expected == "clean":
                        self.assertEqual(obj["status"], "READY_FOR_EXCEL_CROSSCHECK")
                        self.assertEqual((ref["status"], ref["limit"]), ("AUTO_REFERENCE", 109000))
                    else:
                        self.assertEqual(obj["status"], "REQUIRES_REVIEW")
                        self.assertEqual(ref, {"status": "HOLD", "reason": expected})
                        self.assertNotIn("AUTO_LIMIT\t109000", b.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
