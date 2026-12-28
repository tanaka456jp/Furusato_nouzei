"""Single-slip amount contract. Real Python producer + VBA source checks + binary64 model.
This suite does not execute Excel/VBA or establish native worksheet acceptance.
"""
from pathlib import Path
from decimal import Decimal
from io import StringIO
import csv
import os
import random
import re
import unittest

from withholding_reader import finish, _write_bridge_rows

MAX_AMOUNT = 10**12
SOURCE = Path(os.environ.get("FURUSATO_SOURCE_VBA",
              Path(__file__).resolve().parents[1] / "vba" / "TaxLawUpdater.bas")).read_text("utf-8")


def parse_model(raw):
    if not 0 < len(raw) <= 13 or (len(raw) > 1 and raw[0] == "0"):
        return None
    amount = 0.0
    for ch in raw:
        digit = ord(ch) - 48
        if not 0 <= digit <= 9:
            return None
        amount = amount * 10.0 + digit
        if amount > MAX_AMOUNT:
            return None
    return amount


def oracle(raw):
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,12})", raw):
        return None
    n = int(raw)
    return n if n <= MAX_AMOUNT else None


def corpus():
    toks = ["", "00", "00001", "0"*4096, "9"*4096, "+1", "-0", "1,234",
            "10.0", "1e6", "1E+3", "1 ", " 1", "\t1", "\x001", "1\n", "1\r",
            "１", "٣", "−1", "&H10", "&O7", "1_200", "￥123"]
    for k in range(14):
        for i in range(max(0, 10**k-5), 10**k+6):
            raw = str(i)
            toks.extend([raw, "0"+raw, raw+".0000000000000000001"])
    r = random.Random(58001)
    for _ in range(240):
        raw = str(r.randrange(2*MAX_AMOUNT))
        toks.extend([raw, raw[:3]+r.choice(" .+,e-")+raw[3:]])
    return sorted(set(toks))


class AmountBridgeTests(unittest.TestCase):
    def test_real_producer_and_round_trip(self):
        for n in (0, 1, 999_999, 8_765_432, MAX_AMOUNT-1, MAX_AMOUNT):
            fields = dict(salary_gross=n, income_tax_withheld=0, social_insurance=0)
            result = finish(2026, fields, "STRUCTURED_JSON")
            out = StringIO()
            _write_bridge_rows(result, csv.writer(out, delimiter="\t"))
            tokens = dict(csv.reader(StringIO(out.getvalue()), delimiter="\t"))
            for key, val in fields.items():
                self.assertEqual(tokens[key], str(val))
                self.assertEqual(parse_model(tokens[key]), val)
        for bad in (1.25, True, "123", -1, MAX_AMOUNT+1):
            result = finish(2026, dict(salary_gross=bad, income_tax_withheld=0,
                                      social_insurance=0), "STRUCTURED_JSON")
            self.assertNotIn("salary_gross", result["fields"])
            self.assertIn("INVALID_STRUCTURED_FIELD", result["warnings"])

    def test_contract_and_binary_rounding_witnesses(self):
        for raw in corpus():
            with self.subTest(token=repr(raw)[:50]):
                self.assertEqual(parse_model(raw), oracle(raw))
        for raw in ("1.0000000000000000001", "8800000.00000000001",
                    "999999999999.0000000001", "1000000000000.00001"):
            self.assertNotEqual(Decimal(raw), Decimal(raw).to_integral_value())
            value = float(raw)  # Binary64 only, not a claim about VBA locale.
            self.assertTrue(0 <= value <= MAX_AMOUNT and value.is_integer())
            self.assertIsNone(parse_model(raw))

    def test_vba_helper_matches_bounded_model(self):
        m = re.search(r"^Private Function CheckedSingleBridgeAmount\(ByVal raw As String\) As Double\n(.*?)^End Function",
                      SOURCE, flags=re.M | re.S)
        self.assertIsNotNone(m)
        actual = [s.strip() for s in m[1].splitlines() if s.strip() and not s.strip().startswith("'")]
        self.assertEqual(actual[:-1], [
            "Dim i As Long, digit As Long, amount As Double",
            "If Len(raw) = 0 Or Len(raw) > 13 Then GoTo InvalidAmount",
            'If Len(raw) > 1 And Left$(raw, 1) = "0" Then GoTo InvalidAmount',
            "For i = 1 To Len(raw)", "digit = AscW(Mid$(raw, i, 1)) - 48&",
            "If digit < 0 Or digit > 9 Then GoTo InvalidAmount",
            "amount = amount * 10# + digit",
            "If amount > 1000000000000# Then GoTo InvalidAmount", "Next i",
            "CheckedSingleBridgeAmount = amount", "Exit Function", "InvalidAmount:"])
        self.assertTrue(actual[-1].startswith("Err.Raise vbObjectError + 211,"))

    def test_preflight_mutation_boundary_and_cached_only_writes(self):
        sub = SOURCE.split("Public Sub ImportWithholding()", 1)[1].split("\nEnd Sub", 1)[0]
        positions = [sub.index(token) for token in (
            'fields.Add CStr(fragments(0)), CStr(fragments(1))',
            'If Not fields.Exists("WARNINGS")', 'CheckedSingleWarnings(',
            'If quick Then\n        If Not fields.Exists("AUTO_STATUS")',
            'CheckedSingleAutoLimit(CStr(fields("AUTO_LIMIT")))',
            'Set checkedAmounts = CreateObject("Scripting.Dictionary")',
            'For Each key In fields.Keys', 'Select Case CStr(key)',
            'checkedAmounts.Add CStr(key), CheckedSingleBridgeAmount(CStr(fields(key)))',
            'Err.Raise vbObjectError + 213', 'backup = UniqueBackupPath(ThisWorkbook)',
            'ThisWorkbook.SaveCopyAs backup', 'ResetSeparateInputs home',
            'For Each key In checkedAmounts.Keys', 'value = checkedAmounts(key)',
            'Case "salary_gross": home.Range("B12").Value2 = value')]
        self.assertEqual(positions, sorted(positions))
        applied = sub[positions[-3]:].split("Next key", 1)[0]
        self.assertNotRegex(applied, r"(?i)fields\(|isnumeric\(|cdbl\(|val\(")
        self.assertEqual(sub.count("CheckedSingleBridgeAmount("), 1)
        self.assertEqual(sub.count("checkedAmounts.Add"), 1)
        self.assertNotRegex(sub[:positions[8]], r"(?im)^\s*(?:home|extra)\.Range\([^\n]+?\)\.Value2\s*=")


if __name__ == "__main__":
    unittest.main()
