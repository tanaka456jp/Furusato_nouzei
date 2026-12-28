"""Synthetic, local-only regression for the recovered December candidate."""
import csv
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from withholding_reader import extract, G47_FAMILY_FIELDS
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows, write_batch_bridge, pack_editor_source, REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS, recalculate_file

FIELDS = {"salary_gross": 2_000_000, "salary_reference": 1_260_000,
          "deductions_reference": 1_340_000, "social_insurance": 300_000,
          "income_tax_withheld": 0, "basic_reference": 1_040_000}
SOURCE = {"year": 2026, "format": "PDF_TEXT", "warnings": [], "fields": FIELDS}

def write_structured(path, fields):
    if path.suffix == ".json":
        path.write_text(json.dumps({"schema":"furusato-withholding/v1",
                                    "year":2026,"fields":fields}), encoding="utf-8")
    else:
        with path.open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle, delimiter="\t" if path.suffix==".tsv" else ",")
            writer.writerow(["field", "value"])
            writer.writerows(({"year": 2026} | fields).items())

def batch(middle):
    with patch("withholding_reader.pdf_page_count", return_value=3), \
         patch("withholding_reader.extract", side_effect=[SOURCE,middle,SOURCE]):
        return all_page_rows(Path("synthetic.pdf"), target_year=2026)

def edit(rows, folder, order, warning=None):
    source = folder / f"edit-{order}.tsv"
    dest = folder / f"out-{order}.tsv"
    with source.open("w", newline="", encoding="ascii") as handle:
        writer = csv.DictWriter(handle, fieldnames=INPUT_COLUMNS, delimiter="\t",
                                lineterminator="\n",extrasaction="ignore")
        writer.writeheader()
        for index, row in enumerate(rows):
            wire = dict(row)
            if index==1 and warning is not None:
                wire["EDIT_WARNINGS"]=warning
            writer.writerow(wire)
    recalculate_file(source,dest)
    with dest.open(newline="",encoding="ascii") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))

class RecoveredInputBoundaries(unittest.TestCase):
    def test_real_structured_extraction_no_silent_family_discard(self):
        with tempfile.TemporaryDirectory() as tmp:
            for suffix in (".json",".tsv",".csv"):
                path=Path(tmp)/("synthetic"+suffix)
                for key in sorted(G47_FAMILY_FIELDS):
                    for value in (None,False,0.0,1,31):
                        with self.subTest(suffix=suffix,key=key,value=value):
                            write_structured(path,FIELDS|{key:value})
                            record=extract(path)
                            self.assertIn("INVALID_STRUCTURED_FIELD",record["warnings"])
                            result=make_automatic_reference(record,2026)
                            self.assertEqual(result["status"],"HOLD")
                            self.assertNotIn("limit",result)
                    # Explicit ordinary integer zero remains neutral.
                    write_structured(path,FIELDS|{key:0})
                    self.assertEqual(make_automatic_reference(extract(path),2026)["limit"],13000)
                # Positive-G47 structured route continues to preserve explicit
                # family values; this is extraction coverage, not tax approval.
                controlled=FIELDS|{"income_adjustment":150_000}|{k:1 for k in G47_FAMILY_FIELDS}
                write_structured(path,controlled)
                record=extract(path)
                self.assertNotIn("INVALID_STRUCTURED_FIELD",record["warnings"])
                self.assertTrue(all(record["fields"][k]==1 for k in G47_FAMILY_FIELDS))

    def test_unverified_warn_never_gets_numeric_reference(self):
        for warning in ("UNVERIFIED_TERMINAL_OPPOSITE_HALF","UNVERIFIED_TERMINAL_FIELD_LAYOUT",
                        "OCR_REQUIRES_VERIFICATION","UNVERIFIED_TERMINAL_PRINT"):
            result=make_automatic_reference(SOURCE|{"warnings":[warning]},2026)
            self.assertEqual(result,{"status":"HOLD","reason":"DOCUMENT_UNRELIABLE"})

    def assert_held_middle(self, rows):
        self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","PROVISIONAL"])
        self.assertEqual([r["REFERENCE_LIMIT"] for r in rows],["13000","","13000"])
        self.assertTrue(all(rows[1][k]=="" for k in REPORT_COLUMNS))
        self.assertEqual(rows[1]["FILING_LIMIT"],"")

    def test_imported_metadata_error_does_not_abort_other_people_on_reedit(self):
        for middle,reason in ((SOURCE|{"year":False},"EDIT_YEAR_INVALID"),
                              (SOURCE|{"format":"UNKNOWN_PRIVATE"},"EDIT_SOURCE_OR_MUNICIPALITY_INVALID")):
            with tempfile.TemporaryDirectory() as tmp:
                rows=batch(middle)
                self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","PROVISIONAL"])
                folder=Path(tmp)
                write_batch_bridge(rows,folder/"initial.tsv")
                for i in range(3):
                    rows=edit(rows,folder,i)
                    self.assert_held_middle(rows)
                    self.assertEqual(rows[1]["REASON"],reason)
                    self.assertEqual(rows[1]["EDIT_SALARY_GROSS"],"2000000")
                    self.assertIn("INVALID_EDITOR_WARNING_METADATA",rows[1]["EDIT_WARNINGS"])
                    self.assertNotIn("UNKNOWN_PRIVATE",str(rows))

    def test_reader_year_ocr_and_editor_numeric_boundary_are_isolated(self):
        from withholding_reader import finish
        cases = (
            (finish(None, FIELDS, "PDF_TEXT"), "EDIT_YEAR_INVALID"),
            (finish(2027, FIELDS, "PDF_TEXT"), "EDIT_YEAR_INVALID"),
            (finish(2026, FIELDS, "SCAN_OCR_PAGE_SELECTED"),
             "EDIT_SOURCE_OR_MUNICIPALITY_INVALID"),
            (SOURCE | {"fields": FIELDS | {"life_new": 10**12}},
             "MORTGAGE_LIFE_PREMIUM_REVIEW"),
        )
        for middle, expected in cases:
            with self.subTest(expected=expected, format=middle["format"], year=middle["year"]), tempfile.TemporaryDirectory() as tmp:
                rows=batch(middle)
                self.assertEqual([r["STATUS"] for r in rows],["PROVISIONAL","HOLD","PROVISIONAL"])
                folder=Path(tmp)
                write_batch_bridge(rows,folder/"initial.tsv")
                for i in range(3):
                    rows=edit(rows,folder,i)
                    self.assert_held_middle(rows)
                    self.assertIn("INVALID_EDITOR_WARNING_METADATA",rows[1]["EDIT_WARNINGS"])
                    self.assertEqual(rows[1]["REASON"],expected)
                    self.assertEqual(rows[1]["EDIT_SALARY_GROSS"],"2000000")
                    if middle.get("year")==2027:
                        self.assertEqual(rows[1]["EDIT_SOURCE_YEAR"],"2027")
                    if middle["format"]=="SCAN_OCR_PAGE_SELECTED":
                        self.assertEqual(rows[1]["EDIT_FORMAT"],"SCAN_OCR_PAGE_SELECTED")
                    self.assertEqual(rows[1]["EDIT_LIFE_NEW"],"")

    def test_mixed_known_and_unknown_warning_keeps_diagnostic_not_raw_token(self):
        item=SOURCE|{"warnings":["UNSUPPORTED_WIDOW_MARK_REVIEW","UNSUPPORTED_PRIVATE_42"]}
        rows=batch(item)
        with tempfile.TemporaryDirectory() as tmp:
            rows=edit(rows,Path(tmp),0)
            self.assert_held_middle(rows)
            self.assertEqual(rows[1]["REASON"],"PDF_MULTIPLE_SOURCE_REVIEW")
            self.assertIn("UNSUPPORTED_WIDOW_MARK_REVIEW",rows[1]["EDIT_WARNINGS"])
            self.assertIn("INVALID_EDITOR_WARNING_METADATA",rows[1]["EDIT_WARNINGS"])
            self.assertNotIn("PRIVATE_42",str(rows))

    def test_import_hold_marker_does_not_bypass_full_wire_validation(self):
        cases=(
            ({"EDIT_WARNINGS":"INVALID_EDITOR_WARNING_METADATA|"+"X"*250},
              "EDIT_WARNINGS_INVALID"),
            ({"EDIT_SALARY_GROSS":"not-an-integer"}, "EDIT_NUMERIC_INVALID"),
            ({"EDIT_FORMAT":"UNREGISTERED_SOURCE"}, "EDIT_SOURCE_OR_MUNICIPALITY_INVALID"),
            ({"EDIT_MUNI_CLASS":"UNKNOWN_PRIVATE"}, "EDIT_SOURCE_OR_MUNICIPALITY_INVALID"),
            ({"EDIT_TARGET_YEAR":"2027"}, "EDIT_YEAR_INVALID"),
            ({"EDIT_TRIAL_DONATION":"1234"}, "EDIT_TRIAL_DONATION_INVALID"),
        )
        for changes,reason in cases:
            rows=batch(SOURCE|{"year":False})
            rows[1].update(changes)
            with self.subTest(reason=reason), tempfile.TemporaryDirectory() as tmp:
                with self.assertRaisesRegex(ValueError,reason):
                    edit(rows,Path(tmp),0)
                self.assertFalse((Path(tmp)/"out-0.tsv").exists())

    def test_display_only_ocr_preserves_known_diagnostic_through_reedits(self):
        item=SOURCE|{"format":"SCAN_OCR_PAGE_SELECTED",
                     "warnings":["OCR_REQUIRES_VERIFICATION","UNSUPPORTED_G08_UNPARSED_AMOUNT",
                                 "PRIVATE_42"]}
        with tempfile.TemporaryDirectory() as tmp:
            rows=batch(item)
            folder=Path(tmp)
            for i in range(3):
                rows=edit(rows,folder,i)
                self.assert_held_middle(rows)
                self.assertIn("UNSUPPORTED_G08_UNPARSED_AMOUNT",rows[1]["EDIT_WARNINGS"])
                self.assertIn("OCR_REQUIRES_VERIFICATION",rows[1]["EDIT_WARNINGS"])
                self.assertIn("INVALID_EDITOR_WARNING_METADATA",rows[1]["EDIT_WARNINGS"])
                self.assertNotIn("PRIVATE_42",str(rows))

    def test_valid_original_guard_survives_unknown_and_overflow_warning(self):
        from bulk_salary_only import source_deduction_guard_tags
        original = SOURCE | {"fields": FIELDS | {"life_deduction_reference": 0}}
        tags = source_deduction_guard_tags(original, "MORTGAGE_LIFE_PREMIUM_REVIEW")
        marker = "INVALID_EDITOR_WARNING_METADATA"
        known = "UNSUPPORTED_G08_UNPARSED_AMOUNT"
        item = SOURCE | {"format":"SCAN_OCR_PAGE_SELECTED","warnings":[known]}
        incoming = "|".join([marker,known,*tags,"PRIVATE_42"])
        self.assertLessEqual(len(incoming),250)
        with tempfile.TemporaryDirectory() as tmp:
            folder=Path(tmp)
            rows=batch(item)
            for i in range(3):
                rows=edit(rows,folder,i,incoming if i == 0 else None)
                self.assert_held_middle(rows)
                self.assertIn("|".join(tags),rows[1]["EDIT_WARNINGS"])
                self.assertIn(known,rows[1]["EDIT_WARNINGS"])
                self.assertNotIn("PRIVATE_42",str(rows))
        many = ["UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT",
                "UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS",
                "UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED",
                "UNSUPPORTED_NATIVE_BODY_TEXT_UNREADABLE",
                "UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE",
                "UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW"]
        packed = pack_editor_source(original|{"warnings":many,"source_guard_tags":tags},2026)
        self.assertIn("INVALID_EDITOR_WARNING_OVERFLOW",packed["EDIT_WARNINGS"])
        self.assertIn("|".join(tags),packed["EDIT_WARNINGS"])
        self.assertLessEqual(len(packed["EDIT_WARNINGS"]),250)

    def test_display_only_overflow_keeps_metadata_marker_and_max_guard(self):
        from bulk_salary_only import source_deduction_guard_tags
        max_original = SOURCE | {"fields": FIELDS | {
            "deductions_reference": 10**12, "life_deduction_reference": 10**12}}
        tags = source_deduction_guard_tags(max_original,"MORTGAGE_DEDUCTION_DETAIL_REVIEW")
        warnings = ["UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT",
                    "UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS",
                    "UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED",
                    "UNSUPPORTED_NATIVE_BODY_TEXT_UNREADABLE",
                    "UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE",
                    "UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW"]
        for source_tags in ([],tags):
            item=SOURCE|{"format":"SCAN_OCR_PAGE_SELECTED","warnings":warnings,
                         "source_guard_tags":source_tags}
            packed=pack_editor_source(item,2026)
            self.assertIn("INVALID_EDITOR_WARNING_OVERFLOW",packed["EDIT_WARNINGS"])
            self.assertIn("INVALID_EDITOR_WARNING_METADATA",packed["EDIT_WARNINGS"])
            self.assertLessEqual(len(packed["EDIT_WARNINGS"]),250)
            if source_tags:
                self.assertIn("|".join(source_tags),packed["EDIT_WARNINGS"])
            with tempfile.TemporaryDirectory() as tmp:
                rows=batch(item)
                folder=Path(tmp)
                for i in range(3):
                    rows=edit(rows,folder,i)
                    self.assert_held_middle(rows)
                    self.assertIn("INVALID_EDITOR_WARNING_METADATA",rows[1]["EDIT_WARNINGS"])
                    self.assertIn("INVALID_EDITOR_WARNING_OVERFLOW",rows[1]["EDIT_WARNINGS"])
                    if source_tags:
                        self.assertIn("|".join(source_tags),rows[1]["EDIT_WARNINGS"])

    def test_legacy_wire_integrity_unchanged_without_import_error_marker(self):
        rows=batch(SOURCE)
        rows[1]["EDIT_SOURCE_YEAR"]=""
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,"EDIT_YEAR_INVALID"):
                edit(rows,Path(tmp),0)
            self.assertFalse((Path(tmp)/"out-0.tsv").exists())

    def test_unknown_provenance_tokens_not_echoed(self):
        for warning in ("EDITOR_ORIG_PRIVATE_42",
                        "EDITOR_ORIG_V1|EDITOR_ORIG_PRIVATE_42","PRIVATE_42"):
            with tempfile.TemporaryDirectory() as tmp:
                rows=batch(SOURCE)
                folder=Path(tmp)
                rows=edit(rows,folder,0,warning)
                self.assert_held_middle(rows)
                self.assertNotIn("PRIVATE_42",str(rows))
                rows=edit(rows,folder,1)
                self.assert_held_middle(rows)
                self.assertNotIn("PRIVATE_42",str(rows))
        packed=pack_editor_source(SOURCE|{"source_guard_tags":["EDITOR_ORIG_PRIVATE_42"]},2026)
        self.assertEqual(packed["EDIT_WARNINGS"],"INVALID_EDITOR_SOURCE_METADATA")

if __name__=="__main__":
    unittest.main()
