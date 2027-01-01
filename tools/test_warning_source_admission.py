"""Warning admission through the real local model, batch and edit wire.

Only the document acquisition boundary is injected: a future or damaged
reader can return an unrecognized diagnostic. Real calculation, bridge,
ASCII file writes, readback and repeated recalculation are used; no original
PDF, Excel, Windows runner or customer information is needed.
"""
from contextlib import ExitStack
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import bulk_salary_only as bulk
from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from recipient_name import encode
import withholding_reader

MISSING = object()
BAD = (
    ["FUTURE_READER_REVIEW"], ["future_reader_review"], ["UNKNOWN123"],
    ["INCOMPLETE_OR_UNVERIFIED", "FUTURE_READER_REVIEW"],
    ["UNVERIFIED_SOURCE_ONLY"], ["UNVERIFIED_TERMINAL_PARTIAL_PAIR"],
    ["OCR_REQUIRES_VERIFICATION"], ["UNSUPPORTED_UNKNOWN_SYNTHETIC"],
    ["CONFLICT_social_insurance"], ["UNVERIFIED_TERMINAL_PRINT"],
    [""], ["?RAW_TEXT"], ["X"*65], [None], [1], [{}],
    None, False, 0, "", (), {}, MISSING,
)
GOOD = ([], ["INCOMPLETE_OR_UNVERIFIED"], ["MULTIPAGE_SELECTED_PAGE_REVIEW"],
        ["MULTIPAGE_SELECTED_PAGE_REVIEW", "INCOMPLETE_OR_UNVERIFIED"])
FORMATS = ("PDF_TEXT", "PDF_PAGE_SELECTED", "STRUCTURED_JSON", "TEXT_LABELS")
AMOUNTS = ("REFERENCE_LIMIT", "FILING_LIMIT", "FILING_TRIAL_DONATION",
           "FILING_TRIAL_BURDEN", *bulk.REPORT_COLUMNS)


def source(warnings=(), fmt="PDF_TEXT"):
    # Exactly reconciled synthetic ordinary salary, no customer data.
    r = {"year": 2026, "format": fmt,
         "schema": "furusato-withholding-extract/v1",
         "status": "READY_FOR_EXCEL_CROSSCHECK",
         "recipient_name_hex": encode("架空 甲"),
         "municipality_hint": {"class": "STANDARD"},
         "fields": {"salary_gross": 7000000, "salary_reference": 5200000,
                    "income_tax_withheld": 284300, "social_insurance": 1000000,
                    "basic_reference": 670000, "deductions_reference": 1670000,
                    "under16_count": 0}}
    if warnings is not MISSING:
        r["warnings"] = warnings
    return r


def import_rows(rows, target=2026):
    with ExitStack() as stack:
        stack.enter_context(patch.object(withholding_reader, "pdf_page_count", return_value=len(rows)))
        stack.enter_context(patch.object(withholding_reader, "extract", side_effect=rows))
        if hasattr(withholding_reader, "PdfBatchSnapshot"):
            stack.enter_context(patch.object(withholding_reader, "PdfBatchSnapshot"))
        return bulk.all_page_rows(Path("synthetic-only.pdf"), target)


def write_edit(path, rows):
    with path.open("x", encoding="ascii", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=INPUT_COLUMNS,
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows({k: row[k] for k in INPUT_COLUMNS} for row in rows)


def read_rows(path):
    with path.open(encoding="ascii", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t", strict=True))


def two_edits(rows, *, actual_edit=False):
    with TemporaryDirectory(prefix="warning-source-synthetic-") as tmp:
        d = Path(tmp)
        bridge = d / "import.tsv"
        # Write exactly the existing actual import wire; independent output.
        bulk.write_batch_bridge(rows, bridge)
        first = read_rows(bridge)
        if actual_edit:
            first[0]["EDIT_SOCIAL_INSURANCE"] = "1100000"
        source_path, out = d / "edit.tsv", d / "edit-out.tsv"
        write_edit(source_path, first)
        original = source_path.read_bytes()
        assert recalculate_file(source_path, out) == len(rows)
        assert source_path.read_bytes() == original
        result = read_rows(out)
        source2, out2 = d / "edit2.tsv", d / "edit2-out.tsv"
        write_edit(source2, result)
        original2 = source2.read_bytes()
        assert recalculate_file(source2, out2) == len(rows)
        assert source2.read_bytes() == original2
        second = read_rows(out2)
        return first, result, second


class WarningSourceAdmissionTests(unittest.TestCase):
    def assert_no_reference(self, row):
        self.assertEqual(row["STATUS"], "HOLD")
        self.assertTrue(all(row[k] == "" for k in AMOUNTS), row["REASON"])

    def test_direct_known_and_unknown_warnings(self):
        for fmt in FORMATS:
            baseline = make_automatic_reference(source([], fmt), 2026)
            self.assertEqual((baseline["status"], baseline["limit"]), ("AUTO_REFERENCE", 109000))
            for w in GOOD:
                with self.subTest(fmt=fmt, good=w):
                    result = make_automatic_reference(source(w, fmt), 2026)
                    self.assertEqual(result, baseline)
            for w in BAD:
                with self.subTest(fmt=fmt, bad=repr(w)):
                    result = make_automatic_reference(source(w, fmt), 2026)
                    self.assertEqual(result.get("status"), "HOLD")
                    self.assertNotIn("limit", result)
                    self.assertNotIn("filing_limit", result)
                    self.assertNotIn("report_trace", result)
            self.assertEqual(make_automatic_reference(
                source(["UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW"], fmt), 2026),
                {"status": "HOLD", "reason": "SOURCE_TAX_NOT_RECONCILED"})

    def test_import_and_two_edit_rounds_preserve_other_person(self):
        # A valid source with otherwise identical values remains unchanged
        # whenever a different page has unverifiable warning metadata.
        for fmt in FORMATS:
            healthy = source([], fmt)
            normal = import_rows([healthy, healthy])
            _, ref1, ref2 = two_edits(normal)
            self.assertEqual(ref1, ref2)
            self.assertEqual(ref1[1]["REFERENCE_LIMIT"], "109000")
            for warning in BAD:
                with self.subTest(fmt=fmt, warning=repr(warning)):
                    rows = import_rows([source(warning, fmt), healthy])
                    self.assert_no_reference(rows[0])
                    self.assertEqual(rows[1], normal[1])
                    for actual_edit in (False, True):
                        first, r1, r2 = two_edits(rows, actual_edit=actual_edit)
                        self.assert_no_reference(r1[0])
                        self.assert_no_reference(r2[0])
                        self.assertEqual(r1[1], ref1[1])
                        self.assertEqual(r2[1], ref2[1])
                        self.assertNotIn("FUTURE_READER_REVIEW", r1[0]["EDIT_WARNINGS"])
                        self.assertNotIn("?RAW_TEXT", r1[0]["EDIT_WARNINGS"])
            for warning in GOOD:
                with self.subTest(fmt=fmt, known=warning):
                    rows = import_rows([source(warning, fmt), healthy])
                    self.assertEqual(rows[0]["REFERENCE_LIMIT"], 109000)
                    _, r1, r2 = two_edits(rows)
                    self.assertEqual(r1[0]["REFERENCE_LIMIT"], "109000")
                    self.assertEqual(r1, r2)

    def test_preexisting_unknown_edit_token_cannot_regain_reference(self):
        original = import_rows([source([]), source([])])
        # Existing saved editor TSV may predate the new import sanitizer.
        # Inject only a syntactically well-formed token, not malformed wire.
        for warning in ("FUTURE_READER_REVIEW", "INCOMPLETE_OR_UNVERIFIED|FUTURE_READER_REVIEW",
                        "UNVERIFIED_SOURCE_ONLY", "OCR_REQUIRES_VERIFICATION"):
            with self.subTest(warning=warning):
                with TemporaryDirectory(prefix="legacy-warning-token-") as d:
                    d = Path(d); in1, out1, in2, out2 = (d/n for n in ("in","out","in2","out2"))
                    rows = [dict(r) for r in original]
                    rows[0]["EDIT_WARNINGS"] = warning
                    write_edit(in1, rows)
                    self.assertEqual(recalculate_file(in1,out1), 2)
                    first = read_rows(out1)
                    self.assert_no_reference(first[0])
                    self.assertEqual(first[1]["REFERENCE_LIMIT"],"109000")
                    write_edit(in2, first)
                    self.assertEqual(recalculate_file(in2,out2),2)
                    second = read_rows(out2)
                    self.assert_no_reference(second[0])
                    self.assertEqual(first[1],second[1])
                    self.assertNotIn("FUTURE_READER_REVIEW",second[0]["EDIT_WARNINGS"])

    def test_g73_existing_reader_warning_is_never_promoted(self):
        # A source warning with a bounded actual field suffix must remain
        # a diagnostic, not be treated as a new safe code or raw free text.
        _, codes = withholding_reader.extract_codes([
            (20,50,42,60,"G73"), (50,50,56,60,"1"), (70,50,76,60,"2")])
        self.assertEqual(codes, ["AMBIGUOUS_special_relative_subordinate_count"])
        item = source(codes)
        self.assertEqual(make_automatic_reference(item,2026)["status"],"HOLD")
        rows = import_rows([item,source([])])
        self.assert_no_reference(rows[0])
        _, r1, r2 = two_edits(rows)
        self.assert_no_reference(r1[0])
        self.assert_no_reference(r2[0])
        self.assertEqual(r1[1]["REFERENCE_LIMIT"],"109000")
        if not hasattr(bulk, "SOURCE_GUARD_PREFIX"):
            # Formal and PR9 retain the exact registered G73 diagnostic;
            # the dedicated branch's existing generic marker remains HOLD.
            self.assertEqual(r1[0]["EDIT_WARNINGS"], codes[0].upper())
            self.assertEqual(r2[0]["EDIT_WARNINGS"], codes[0].upper())

    def test_original_g06_editor_tag_is_not_a_reader_warning(self):
        # Only the cumulative formal branch has this provenance vocabulary.
        if not hasattr(bulk, "G06_PREFIX"):
            self.skipTest("no legacy G06 provenance tag on this branch")
        record = source([])
        tag = bulk.G06_PREFIX + "2026_1670000"
        legit = bulk.pack_editor_source(record, 2026,
                                       source_reason="SOURCE_DEDUCTIONS_INCONSISTENT")
        self.assertEqual(legit["EDIT_WARNINGS"],tag)
        fake = source([tag])
        self.assertEqual(make_automatic_reference(fake,2026)["status"],"HOLD")
        self.assertIn("INVALID_EDITOR_WARNING_METADATA",
                      bulk.pack_editor_source(fake,2026)["EDIT_WARNINGS"].split("|"))
        with TemporaryDirectory(prefix="g06-tag-origin-") as d:
            d=Path(d); first, out1, second, out2=(d/n for n in ("in","out","in2","out2"))
            write_edit(first,[{"PAGE":1,"RECIPIENT_NAME_HEX":record["recipient_name_hex"],**legit}])
            self.assertEqual(recalculate_file(first,out1),1)
            r1=read_rows(out1)
            self.assertEqual(r1[0]["REFERENCE_LIMIT"],"109000")
            self.assertEqual(r1[0]["EDIT_WARNINGS"],tag)
            write_edit(second,r1);self.assertEqual(recalculate_file(second,out2),1)
            self.assertEqual(r1,read_rows(out2))
            # A previously invalid ambiguous duplicate must not turn into
            # valid source provenance after the serializer deduplicates it.
            bad1, badout1, bad2, badout2=(d/n for n in ("b1","bo1","b2","bo2"))
            colliding=dict(legit,EDIT_WARNINGS=tag+"|"+tag)
            write_edit(bad1,[{"PAGE":1,"RECIPIENT_NAME_HEX":record["recipient_name_hex"],**colliding}])
            self.assertEqual(recalculate_file(bad1,badout1),1)
            v=read_rows(badout1)
            self.assert_no_reference(v[0])
            self.assertIn("INVALID_EDITOR_WARNING_METADATA",v[0]["EDIT_WARNINGS"].split("|"))
            write_edit(bad2,v);self.assertEqual(recalculate_file(bad2,badout2),1)
            self.assert_no_reference(read_rows(badout2)[0])

if __name__ == "__main__":
    unittest.main(verbosity=2)
