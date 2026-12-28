"""Synthetic JSON tax-field identifiers at the actual extract -> CLI publication boundary."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


READER = Path(__file__).with_name("withholding_reader.py")
BASE = {"salary_gross": 7000000, "salary_reference": 5200000,
        "basic_reference": 670000, "social_insurance": 1000000,
        "deductions_reference": 1670000, "income_tax_withheld": 284300}
TOKEN = "FICTIONAL_PRIVATE_MARKER"


def document(fields=None, **extra):
    return {"schema": "furusato-withholding/v1", "year": 2026,
            "fields": BASE | (fields or {}), **extra}


class StructuredJsonKeyGate(unittest.TestCase):
    def run_case(self, value, *, rejected=False, existing=False):
        with TemporaryDirectory() as tmp:
            d = Path(tmp)
            src, out, bridge = d / "source.json", d / "report.json", d / "bridge.tsv"
            raw = (value if isinstance(value, str) else json.dumps(value)).encode("utf-8")
            src.write_bytes(raw)
            if existing:
                out.write_bytes(b"previous report")
                bridge.write_bytes(b"previous bridge")
            proc = subprocess.run([sys.executable, str(READER), "--input", str(src),
                                   "--output", str(out), "--bridge", str(bridge),
                                   "--auto-reference-year", "2026"],
                                  capture_output=True, text=True, timeout=30)
            self.assertEqual(src.read_bytes(), raw)
            self.assertNotIn(TOKEN, proc.stdout + proc.stderr)
            if rejected:
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr.strip()),
                                 (2, "", "READ_ERROR_ValueError"))
                if existing:
                    self.assertEqual((out.read_bytes(), bridge.read_bytes()),
                                     (b"previous report", b"previous bridge"))
                else:
                    self.assertFalse(out.exists())
                    self.assertFalse(bridge.exists())
                return
            self.assertEqual(proc.returncode, 0, proc.stderr)
            contents, wire = out.read_text(encoding="utf-8"), bridge.read_text(encoding="utf-8")
            self.assertNotIn(TOKEN, contents + wire)
            return json.loads(contents), wire

    def test_damaged_optional_required_and_family_names_are_rejected(self):
        for key in ("salary_gross", "life_old", "spouse_eligibility_flag",
                    "income_adjustment", "mortgage_possible_credit", "dependent_general_count"):
            for i, damaged in enumerate((key + " ", "　" + key, key + '"', '"' + key,
                                         key + "\x1c", key[:2] + "\x1f" + key[2:])):
                # salary_gross is present under its canonical name as well;
                # a canonical name never cures a second conflicting spelling.
                with self.subTest(key=key, i=i):
                    self.run_case(document({damaged: 1}), rejected=True, existing=i % 2 == 0)

    def test_envelope_members_match_only_the_envelope_namespace(self):
        for key, v in (("year", 2025), ("fields", {"life_old": 12000}),
                       ("schema", "different")):
            with self.subTest(key=key):
                self.run_case(document(**{key + '"': v}), rejected=True)
        # Ignore non-consumed keys, including in nested metadata. Do not echo
        # nested metadata or interpret a field member as an envelope key.
        canonical, wire = self.run_case(document())
        ordinary, other = self.run_case(document(
            {"unknown": {"life_old ": TOKEN}, " year": TOKEN, 'u"nknown': TOKEN},
            **{"metadata": {"year ": TOKEN}, "life_old ": TOKEN}))
        self.assertEqual((ordinary, other), (canonical, wire))
        self.assertEqual(canonical["automatic_reference"]["status"], "AUTO_REFERENCE")
        self.assertEqual(canonical["automatic_reference"]["limit"], 109000)

    def test_duplicate_members_and_invalid_values_remain_guarded(self):
        raw = json.dumps(document({"life_old": 1}))
        self.run_case(raw.replace('"life_old": 1', '"life_old": 1, "life_old": 2'), rejected=True)
        for bad in (True, 0.5, -1, None, TOKEN):
            with self.subTest(bad=bad):
                obj, _ = self.run_case(document({"life_old": bad}))
                self.assertEqual(obj["automatic_reference"]["status"], "HOLD")
                self.assertIn("INVALID_STRUCTURED_FIELD", obj["warnings"])
                self.assertNotIn("life_old", obj["fields"])

    def test_positive_g47_count_scope_and_zero_withholding_are_unchanged(self):
        for adjustment, count, admitted in ((10000, 1, True), (0, 1, False), (0, 0, False)):
            with self.subTest(adjustment=adjustment, count=count):
                obj, _ = self.run_case(document({"income_adjustment": adjustment,
                    "dependent_general_count": count, "income_tax_withheld": 0}))
                self.assertEqual(obj["fields"]["income_tax_withheld"], 0)
                self.assertEqual("dependent_general_count" in obj["fields"], admitted)
                if admitted:
                    self.assertEqual(obj["fields"]["dependent_general_count"], count)
                if not admitted and count:
                    self.assertEqual(obj["automatic_reference"]["status"], "HOLD")
                    self.assertIn("INVALID_STRUCTURED_FIELD", obj["warnings"])


if __name__ == "__main__":
    unittest.main()
