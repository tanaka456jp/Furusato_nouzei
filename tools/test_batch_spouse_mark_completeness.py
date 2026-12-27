"""Synthetic private-editor round trips; G09 is not a numeric deduction."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import REPORT_COLUMNS, pack_editor_source
from recipient_name import encode


def synthetic(extra):
    fields = {"salary_gross": 7_000_000, "salary_reference": 5_200_000,
              "basic_reference": 670_000, "social_insurance": 1_000_000,
              "income_tax_withheld": 284_300, "deductions_reference": 1_670_000}
    fields.update(extra)
    return {"year": 2026, "format": "PDF_TEXT", "warnings": [],
            "municipality_hint": {"class": "STANDARD"}, "fields": fields}


def recalc(folder, serial, rows):
    inp, out = (folder / f"{serial}.{kind}.tsv" for kind in ("in", "out"))
    with inp.open("w", encoding="ascii", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=INPUT_COLUMNS, delimiter="\t")
        writer.writeheader()
        writer.writerows({k: r[k] for k in INPUT_COLUMNS} for r in rows)
    count = recalculate_file(inp, out)
    with out.open(encoding="ascii", newline="") as handle:
        result = list(csv.DictReader(handle, delimiter="\t"))
    assert count == len(result)
    return result


class SpouseMarkCompleteness(unittest.TestCase):
    def test_one_person_never_infers_absence_from_mark_or_invalid_code(self):
        for flag in (1, 2, 9, 999):
            for tax in (0, 284_300):
                for person in (0, 1, 2):
                    for mode in ("mark_only", "with_details"):
                        extra = {"income_tax_withheld": tax, "spouse_eligibility_flag": flag}
                        if mode == "with_details":
                            extra.update(spouse_deduction_reference=380_000,
                                         spouse_income_reference=0)
                        with self.subTest(flag=flag, tax=tax, person=person, mode=mode), TemporaryDirectory() as tmp:
                            folder = Path(tmp)
                            controls = [{"PAGE": i+1, "RECIPIENT_NAME_HEX": encode(n),
                                         **pack_editor_source(synthetic({}), 2026)}
                                        for i, n in enumerate(("試験 甲", "試験 乙", "試験 丙"))]
                            baseline = recalc(folder, 0, controls)
                            rows = [dict(row) for row in controls]
                            rows[person].update(pack_editor_source(synthetic(extra), 2026))
                            for serial in (1, 2):
                                rows = recalc(folder, serial, rows)
                                r = rows[person]
                                self.assertEqual(r["SOURCE_TAX"], str(tax))
                                self.assertEqual(r["EDIT_SPOUSE_ELIGIBILITY_FLAG"], str(flag))
                                self.assertEqual(r["RECIPIENT_NAME_HEX"], controls[person]["RECIPIENT_NAME_HEX"])
                                if flag == 1 and mode == "with_details":
                                    self.assertEqual(r["STATUS"], "PROVISIONAL")
                                    self.assertEqual(r["TOTAL_DEDUCTIONS"], "2050000")
                                else:
                                    self.assertEqual((r["STATUS"], r["REASON"]),
                                                     ("HOLD", "EDIT_SPOUSE_DEDUCTION_REVIEW"))
                                    self.assertTrue(all(r[k] == "" for k in
                                        ("REFERENCE_LIMIT", "FILING_LIMIT", *REPORT_COLUMNS)))
                                for i in range(3):
                                    if i != person:
                                        self.assertEqual(rows[i], baseline[i])

    def test_direct_source_holds_mark_only_and_keeps_ordinary_zero_controls(self):
        for target in (2026,):
            baseline = make_automatic_reference(synthetic({}), target)
            self.assertEqual(baseline["status"], "AUTO_REFERENCE")
            self.assertEqual(make_automatic_reference(synthetic(
                {"spouse_eligibility_flag": 0}), target), baseline)
            for flag in (1, 2, 999):
                result = make_automatic_reference(synthetic(
                    {"spouse_eligibility_flag": flag}), target)
                self.assertEqual(result, {"status": "HOLD", "reason":
                                          "MORTGAGE_SPOUSE_DEDUCTION_REVIEW"})


if __name__ == "__main__":
    unittest.main()
