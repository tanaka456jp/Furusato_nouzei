"""Synthetic-only local batch edit, no customer source files."""
import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from audit_withholding_reconciliation import progressive_income_tax
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from bulk_salary_only import pack_editor_source, write_batch_bridge
from recipient_name import encode


def source(*, mortgage=False, insurance=0):
    fields = {
        "salary_gross": 7_000_000,
        "salary_reference": 5_200_000,
        "social_insurance": 1_000_000,
        "income_tax_withheld": 284300,
    }
    if insurance:
        fields["life_new"] = insurance
        fields["income_tax_withheld"] = 243500  # replaced in test if needed
    if mortgage:
        fields.update({
            "mortgage_credit": 278_500, "mortgage_possible_credit": 300_000,
            "mortgage_occupancy_year": 2024, "mortgage_claim_count": 1,
            "income_tax_withheld": 0,
        })
    return {"year": 2026, "format": "PDF_TEXT", "warnings": [],
            "municipality_hint": {"class": "STANDARD"}, "fields": fields}


def data_row(page, record):
    packed = pack_editor_source(record, 2026)
    return {"PAGE": page, "RECIPIENT_NAME_HEX": encode(
        "山田 太郎" if page == 1 else "佐藤 花子"),
        **packed}


class BatchManualEditTests(unittest.TestCase):
    def make_files(self, rows):
        folder = TemporaryDirectory(prefix="synthetic_batch_edit_")
        self.addCleanup(folder.cleanup)
        input_file = Path(folder.name) / "edit.tsv"
        output = Path(folder.name) / "out.tsv"
        with input_file.open("w", encoding="ascii", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=INPUT_COLUMNS,
                                    delimiter="\t", lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        return input_file, output

    def test_imported_printed_deduction_hold_survives_recalculation(self):
        from unittest.mock import patch
        from test_source_salary_high_adjustment import make
        from withholding_reader import finish
        from automatic_slip_reference import make_automatic_reference
        from bulk_salary_only import all_page_rows, EDIT_COLUMNS
        def read(delta):
            item = make(2026, 9_000_000, 0)
            return finish(2026, {**item["fields"], **delta}, "STRUCTURED_JSON")
        clean = read({})
        g27 = read({"life_deduction_reference": 5000})
        g06 = read({"deductions_reference": 1825000, "income_tax_withheld": 630400})
        repair = read({"deductions_reference": 1825000, "income_tax_withheld": 630400,
                       "life_deduction_reference": 5000})
        with patch("withholding_reader.pdf_page_count", return_value=4), \
             patch("withholding_reader.extract", side_effect=[clean, g27, g06, repair]):
            imported = all_page_rows(Path("synthetic.pdf"), 2026)
        self.assertEqual([r["REASON"] for r in imported],
            ["AUTO_SOURCE_ASSUMPTION", "MORTGAGE_LIFE_PREMIUM_REVIEW",
             "MORTGAGE_DEDUCTION_DETAIL_REVIEW", "MORTGAGE_LIFE_PREMIUM_REVIEW"])
        rows = [{"PAGE": r["PAGE"], "RECIPIENT_NAME_HEX": "", **{k:r[k] for k in EDIT_COLUMNS}} for r in imported]
        original_tags = [r["EDIT_WARNINGS"] for r in rows]
        self.assertIn("INVALID_EDITOR_ORIG_GUARD_V1", original_tags[1])
        self.assertIn("EDITOR_ORIG_G27_5000", original_tags[1])
        self.assertIn("EDITOR_ORIG_G06_1825000", original_tags[2])
        self.assertIn("EDITOR_ORIG_G27_MISSING", original_tags[2])
        inp, out = self.make_files(rows)
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            result = list(csv.DictReader(stream, delimiter="	"))
        self.assertEqual([r["STATUS"] for r in result], ["PROVISIONAL","HOLD","HOLD","HOLD"])
        self.assertEqual([r["EDIT_WARNINGS"] for r in result], original_tags)
        for held in result[1:]:
            self.assertEqual(held["REFERENCE_LIMIT"], "")
            self.assertEqual(held["FILING_LIMIT"], "")
            self.assertTrue(all(held[k] == "" for k in held if k.startswith("R_")))
        self.assertEqual(result[1]["SOURCE_TAX"], "631400")
        # Genuine input correction reaches both independently preserved printed amounts.
        rows[3]["EDIT_LIFE_NEW"] = 5000
        inp, out = self.make_files(rows)
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            result = list(csv.DictReader(stream, delimiter="	"))
        self.assertEqual(result[3]["STATUS"], "PROVISIONAL", result[3])
        self.assertEqual(result[3]["REASON"], "EDIT_SCENARIO")
        self.assertEqual(result[3]["EDIT_WARNINGS"], original_tags[3])
        self.assertEqual(result[3]["SOURCE_TAX"], "630400")
        self.assertEqual(result[3]["TOTAL_DEDUCTIONS"], "1825000")
        # A later edit back to the inconsistent inputs cannot erase provenance.
        roundtrip = [{k:r[k] for k in INPUT_COLUMNS} for r in result]
        roundtrip[3]["EDIT_LIFE_NEW"] = ""
        inp, out = self.make_files(roundtrip)
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            again = list(csv.DictReader(stream, delimiter="	"))
        self.assertEqual(again[3]["STATUS"], "HOLD")
        self.assertEqual(again[3]["EDIT_WARNINGS"], original_tags[3])


    def test_original_basic_hold_cannot_be_recalculated_away(self):
        from unittest.mock import patch
        from test_source_salary_high_adjustment import make
        from withholding_reader import finish
        from bulk_salary_only import all_page_rows, REPORT_COLUMNS
        marker = "INVALID_EDITOR_LEGACY_SOURCE_REIMPORT"
        for year, target in ((2025, 2025), (2025, 2026), (2026, 2026)):
            fixture = make(year, 9_000_000, 0)["fields"]
            def result(fmt, basic):
                fields = fixture.copy()
                if basic is None:
                    fields.pop("basic_reference")
                else:
                    fields["basic_reference"] = basic
                return finish(year, fields, fmt)
            cases = [result("PDF_TEXT", fixture["basic_reference"]),
                     result("PDF_TEXT", 0),
                     result("PDF_PAGE_SELECTED", fixture["basic_reference"] + 1),
                     result("PDF_TEXT", None), result("STRUCTURED_JSON", None),
                     result("STRUCTURED_JSON", fixture["basic_reference"] - 1)]
            with patch("withholding_reader.pdf_page_count", return_value=len(cases)), \
                 patch("withholding_reader.extract", side_effect=cases):
                rows = all_page_rows(Path("synthetic.pdf"), target)
            for i in (1, 2, 3, 5):
                self.assertEqual(rows[i]["REASON"], "MORTGAGE_BASIC_DEDUCTION_REVIEW")
                self.assertIn(marker, rows[i]["EDIT_WARNINGS"].split("|"))
            for i in (0, 4):
                self.assertNotIn(marker, rows[i]["EDIT_WARNINGS"].split("|"))
            for repeat in range(2):
                wire = [{k: r[k] for k in INPUT_COLUMNS} for r in rows]
                # Changing an editable input must not remove the original G46 gate.
                if repeat:
                    wire[1]["EDIT_SOCIAL_INSURANCE"] = "1150000"
                inp, out = self.make_files(wire)
                self.assertEqual(recalculate_file(inp, out), len(cases))
                with out.open(encoding="ascii", newline="") as stream:
                    rows = list(csv.DictReader(stream, delimiter="\t"))
                for i in (1, 2, 3, 5):
                    self.assertEqual((rows[i]["STATUS"], rows[i]["REASON"]),
                                     ("HOLD", "EDIT_SOURCE_REIMPORT_REQUIRED"))
                    self.assertIn(marker, rows[i]["EDIT_WARNINGS"].split("|"))
                    for key in ("REFERENCE_LIMIT", "FILING_LIMIT", "TOTAL_DEDUCTIONS",
                                "FILING_TRIAL_BURDEN", *REPORT_COLUMNS):
                        self.assertEqual(rows[i][key], "")
                for i in (0, 4):
                    self.assertEqual(rows[i]["STATUS"], "PROVISIONAL")
                    self.assertGreater(int(rows[i]["REFERENCE_LIMIT"]), 0)

    def test_basic_source_reimport_marker_survives_editor_warning_overflow(self):
        from bulk_salary_only import _SOURCE_WARNING_CODES
        e = source()
        e["warnings"] = sorted(code for code in _SOURCE_WARNING_CODES if code.startswith("INVALID_MULTIFORM_"))
        raw = pack_editor_source(e, 2026, source_hold_reason="MORTGAGE_BASIC_DEDUCTION_REVIEW")
        self.assertEqual(raw["EDIT_WARNINGS"],
                         "INVALID_EDITOR_WARNING_OVERFLOW|INVALID_EDITOR_LEGACY_SOURCE_REIMPORT")

    def test_malformed_source_provenance_and_legacy_hold_are_fail_closed(self):
        from bulk_salary_only import source_deduction_guard_tags
        item = source()
        item["fields"].update(deductions_reference=1670000, life_deduction_reference=5000)
        tags = source_deduction_guard_tags(item, "MORTGAGE_LIFE_PREMIUM_REVIEW")
        variants = [
            tags[:-1], tags[1:], tags + [tags[1]],
            [*tags[:3], "EDITOR_ORIG_G06_01", *tags[4:]],
            [*tags[:2], "EDITOR_ORIG_YEAR_2025", *tags[3:]],
            ["INVALID_EDITOR_LEGACY_SOURCE_REIMPORT"],
        ]
        rows = [data_row(i + 1, item) for i in range(len(variants))]
        for row, bad in zip(rows, variants):
            row["EDIT_WARNINGS"] = "|".join(bad)
        inp, out = self.make_files(rows)
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            result = list(csv.DictReader(stream, delimiter="	"))
        self.assertTrue(all(r["STATUS"] == "HOLD" and not r["REFERENCE_LIMIT"] for r in result))
        self.assertEqual(result[-1]["REASON"], "EDIT_SOURCE_REIMPORT_REQUIRED")

    def test_both_tax_modes_and_derived_total_are_independent_per_person(self):
        rows = [data_row(1, source()), data_row(2, source(mortgage=True))]
        input_file, output = self.make_files(rows)
        self.assertEqual(recalculate_file(input_file, output), 2)
        with output.open(encoding="ascii", newline="") as stream:
            out = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(out[0]["TOTAL_DEDUCTIONS"], "1670000")
        self.assertEqual(out[1]["TOTAL_DEDUCTIONS"], "1670000")
        self.assertEqual(out[0]["STATUS"], "PROVISIONAL", out[0])
        self.assertEqual(out[0]["REFERENCE_LIMIT"], out[0]["FILING_LIMIT"])
        self.assertEqual(out[1]["STATUS"], "PROVISIONAL", out[1])
        self.assertNotEqual(out[1]["FILING_LIMIT"], "")
        self.assertNotEqual(out[0]["RECIPIENT_NAME_HEX"], out[1]["RECIPIENT_NAME_HEX"])
        self.assertEqual(out[1]["EDIT_MORTGAGE_CLAIM_COUNT"], "1")

    def test_first_year_manual_housing_filing_only(self):
        from automatic_slip_reference import make_automatic_reference
        from audit_mortgage_filing import independent_mortgage_filing_ceiling
        item = source(mortgage=True)
        item["fields"]["mortgage_occupancy_year"] = 2026
        item["fields"].update(deductions_reference=1670000, basic_reference=670000)
        self.assertEqual(make_automatic_reference(item, 2026)["status"], "HOLD")
        inp, out = self.make_files([data_row(1, item), data_row(2, source())])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(rows[0]["STATUS"], "PROVISIONAL")
        self.assertEqual(rows[0]["REASON"], "EDIT_FIRST_YEAR_FILING_ONLY")
        self.assertEqual(rows[0]["REFERENCE_LIMIT"], "")
        expected = independent_mortgage_filing_ceiling(year=2026, salary_income=5200000,
            national_deductions=1670000, resident_deductions=1430000,
            mortgage_possible=300000, occupancy_year=2026, municipality="standard")
        self.assertEqual(int(rows[0]["FILING_LIMIT"]), expected["tax_return_thousand_yen_reference"])
        self.assertNotEqual(rows[1]["REFERENCE_LIMIT"], "")
        del item["fields"]["mortgage_possible_credit"]
        inp, out = self.make_files([data_row(1, item)])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            held = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(held["STATUS"], "HOLD")
        self.assertEqual(held["REASON"], "EDIT_MORTGAGE_POSSIBLE_REQUIRED")

    def test_individual_trial_donation_recalculation_is_isolated(self):
        first = data_row(1, source(mortgage=True))
        first["EDIT_TRIAL_DONATION"] = 3_000
        second = data_row(2, source())
        input_file, output = self.make_files([first, second])
        self.assertEqual(recalculate_file(input_file, output), 2)
        with output.open(encoding="ascii", newline="") as stream:
            results = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(results[0]["STATUS"], "PROVISIONAL")
        self.assertEqual(results[0]["FILING_TRIAL_DONATION"], "3000")
        self.assertEqual(results[0]["FILING_TRIAL_BURDEN"], "2005")
        self.assertEqual(results[0]["EDIT_TRIAL_DONATION"], "3000")
        self.assertEqual(results[1]["FILING_TRIAL_DONATION"], "")
        self.assertEqual(results[1]["FILING_TRIAL_BURDEN"], "")
        bad = data_row(1, source(mortgage=True))
        bad["EDIT_TRIAL_DONATION"] = 2500
        input_file, output = self.make_files([bad])
        with self.assertRaisesRegex(ValueError, "TRIAL_DONATION_INVALID"):
            recalculate_file(input_file, output)
        self.assertFalse(output.exists())

    def test_editing_social_insurance_derives_total_and_keeps_source_tax(self):
        row = data_row(1, source())
        row["EDIT_SOCIAL_INSURANCE"] = 1_100_000
        input_file, output = self.make_files([row])
        recalculate_file(input_file, output)
        with output.open(encoding="ascii", newline="") as stream:
            actual = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(actual["TOTAL_DEDUCTIONS"], "1770000")
        self.assertEqual(actual["STATUS"], "PROVISIONAL")
        self.assertNotEqual(actual["REFERENCE_LIMIT"], "")
        self.assertNotEqual(actual["FILING_LIMIT"], "")
        self.assertEqual(actual["REASON"], "EDIT_SCENARIO")
        self.assertEqual(actual["SOURCE_TAX"], "284300")
        self.assertEqual(actual["EDIT_INCOME_TAX_WITHHELD"], "284300")
        self.assertEqual(actual["R_RESIDENT_DEDUCTIONS"], "1530000")
        # The same source tax mismatch is still not accepted by the
        # original withholding reconciliation, only by the editor scenario.
        from audit_withholding_reconciliation import reconcile
        self.assertEqual(reconcile(2026, {**source()["fields"],
            "social_insurance": 1100000, "deductions_reference": 1770000})["source_tax"], "MISMATCH")

    def test_social_edit_reallocates_housing_without_overwriting_original(self):
        row = data_row(1, source(mortgage=True))
        row["EDIT_SOCIAL_INSURANCE"] = 1100000
        inp, out = self.make_files([row])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            actual = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(actual["STATUS"], "PROVISIONAL", actual["REASON"])
        self.assertEqual(actual["REASON"], "EDIT_SCENARIO_HOUSING")
        self.assertEqual(actual["SOURCE_TAX"], "0")
        self.assertEqual(actual["EDIT_MORTGAGE_CREDIT"], "278500")
        self.assertEqual(actual["EDIT_MORTGAGE_POSSIBLE_CREDIT"], "300000")
        self.assertEqual(actual["TOTAL_DEDUCTIONS"], "1770000")
        self.assertNotEqual(actual["REFERENCE_LIMIT"], "")
        self.assertNotEqual(actual["FILING_LIMIT"], "")
        from batch_manual_edit import evidence_from_edit, reconstruct_total, scenario_for_edit
        evidence, target = evidence_from_edit({k: str(v) for k,v in row.items()})
        reconstruct_total(evidence, target)
        modeled = scenario_for_edit(evidence)["fields"]
        self.assertEqual(modeled["mortgage_credit"], progressive_income_tax(3430000))
        self.assertEqual(evidence["fields"]["mortgage_credit"], 278500)

    def test_excel_synthetic_housing_scenario_numeric_expectations(self):
        # Same synthetic inputs as the Excel COM test, independently fixed
        # expected values rather than merely requiring a nonblank limit.
        for social, general, total, one_stop, national_used, resident_used in (
                (1000000, 0, 1670000, 109000, 278500, 21500),
                (1100000, 0, 1770000, 106000, 258500, 41500),
                (1100000, 1, 2150000, 85000, 207500, 92500),
                (1000000, 1, 2050000, 87000, 217500, 82500)):
            with self.subTest(social=social, general=general):
                first = data_row(1, source(mortgage=True))
                first["EDIT_SOCIAL_INSURANCE"] = social
                first["EDIT_DEPENDENT_GENERAL_COUNT"] = general
                first["EDIT_UNDER23_LIFE_ELIGIBLE_FLAG"] = 0
                inp, out = self.make_files([first, data_row(2, source())])
                recalculate_file(inp, out)
                with out.open(encoding="ascii", newline="") as stream:
                    rows = list(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(rows[0]["STATUS"], "PROVISIONAL", rows[0]["REASON"])
                self.assertEqual(rows[0]["TOTAL_DEDUCTIONS"], str(total))
                self.assertEqual(rows[0]["REFERENCE_LIMIT"], str(one_stop))
                self.assertEqual(rows[0]["FILING_LIMIT"], "2000")
                self.assertEqual(rows[0]["SOURCE_TAX"], "0")
                self.assertEqual(rows[0]["EDIT_MORTGAGE_CREDIT"], "278500")
                self.assertEqual(rows[1]["SOURCE_TAX"], "284300")
                self.assertEqual(rows[1]["STATUS"], "PROVISIONAL")
                from batch_manual_edit import evidence_from_edit, reconstruct_total, scenario_for_edit
                evidence, target = evidence_from_edit({k: str(v) for k, v in first.items()})
                reconstruct_total(evidence, target)
                scenario = scenario_for_edit(evidence)
                self.assertEqual(scenario["fields"]["mortgage_credit"], national_used)
                self.assertEqual(300000 - national_used, resident_used)
                first["EDIT_MORTGAGE_CLAIM_COUNT"] = 2
                inp, out = self.make_files([first, data_row(2, source())])
                recalculate_file(inp, out)
                with out.open(encoding="ascii", newline="") as stream:
                    rows = list(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(rows[0]["STATUS"], "HOLD")
                self.assertEqual(rows[0]["REFERENCE_LIMIT"], "")
                self.assertEqual(rows[0]["FILING_LIMIT"], "")
                self.assertEqual(rows[1]["STATUS"], "PROVISIONAL")

    def test_missing_housing_possible_and_fatal_source_warnings(self):
        record = source(mortgage=True)
        del record["fields"]["mortgage_possible_credit"]
        first = data_row(1, record)
        warning_record = source()
        warning_record["warnings"] = ["CONFLICT_social_insurance"]
        second = data_row(2, warning_record)
        self.assertEqual(second["EDIT_WARNINGS"], "CONFLICT_SOCIAL_INSURANCE")
        inp, out = self.make_files([first, second])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            results = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(results[0]["REASON"], "EDIT_MORTGAGE_POSSIBLE_REQUIRED")
        self.assertEqual(results[1]["REASON"], "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
        self.assertTrue(all(r["STATUS"] == "HOLD" and r["REFERENCE_LIMIT"] == "" for r in results))

    def test_cli_keeps_native_pdf_hold_diagnostics_on_editor_roundtrip(self):
        """Recalculate actual wire, including unrelated eligible siblings."""
        import subprocess
        import sys
        from bulk_salary_only import REPORT_COLUMNS, EDIT_COLUMNS
        cases = (
            ("PDF_TEXT", ["UNSUPPORTED_WIDOW_MARK_REVIEW"], "PDF_WIDOW_MARK_REVIEW"),
            ("PDF_PAGE_SELECTED", ["MULTIPAGE_SELECTED_PAGE_REVIEW","UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW"],
             "PDF_SINGLE_PARENT_MARK_REVIEW"),
            ("PDF_TEXT", ["INVALID_LABELLED_basic_reference"], "PDF_G46_AMOUNT_REVIEW"),
            ("PDF_TEXT", ["INVALID_MULTIFORM_income_adjustment"], "PDF_G47_AMOUNT_REVIEW"),
            ("PDF_TEXT", ["UNSUPPORTED_G26_UNPARSED_AMOUNT"], "PDF_G26_INCLUDED_REVIEW"),
            ("PDF_TEXT", ["UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE"], "PDF_REMARKS_TEXT_REVIEW"),
            ("PDF_TEXT", ["UNSUPPORTED_WIDOW_MARK_REVIEW","UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW"],
             "PDF_WIDOW_AND_DEDUCTIONS_REVIEW"),
            ("PDF_TEXT", ["UNSUPPORTED_G46_UNPARSED_AMOUNT","UNSUPPORTED_G47_UNPARSED_AMOUNT"],
             "PDF_MULTIPLE_SOURCE_REVIEW"),
            ("PDF_TEXT", ["UNSUPPORTED_WIDOW_MARK_REVIEW","UNSUPPORTED_UNKNOWN"], "PDF_MULTIPLE_SOURCE_REVIEW"),
            ("PDF_TEXT", ["UNSUPPORTED_WIDOW_MARK_REVIEW_X"], "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW"),
            ("STRUCTURED_JSON", ["UNSUPPORTED_WIDOW_MARK_REVIEW"], "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW"),
        )
        rows = []
        for i,(fmt,warnings,_) in enumerate(cases,1):
            rows.append(data_row(i, dict(source(), format=fmt, warnings=warnings)))
        rows.append(data_row(len(rows)+1, source()))
        def actual_run(rows):
            inp,out = self.make_files(rows)
            run = subprocess.run([sys.executable, str(Path(__file__).with_name("withholding_reader.py")),
                                  "--input", str(inp), "--output", str(out), "--batch-recalculate"],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, timeout=15)
            self.assertEqual(run.returncode, 0, run.stderr)
            with out.open(encoding="ascii", newline="") as handle:
                return list(csv.DictReader(handle, delimiter="\t"))
        result = actual_run(rows)
        self.assertEqual(len(result), len(rows))
        sibling = actual_run([data_row(1, source())])[0]
        for row, orig, (_, _, reason) in zip(result, rows, cases):
            with self.subTest(reason=reason, source=orig["EDIT_WARNINGS"]):
                self.assertEqual((row["STATUS"],row["REASON"]), ("HOLD", reason))
                self.assertTrue(all(row[k] == "" for k in ("REFERENCE_LIMIT","FILING_LIMIT",
                                "FILING_TRIAL_DONATION","FILING_TRIAL_BURDEN", *REPORT_COLUMNS)))
                self.assertEqual({k: row[k] for k in EDIT_COLUMNS},
                                 {k: str(orig[k]) for k in EDIT_COLUMNS})
        self.assertEqual(result[-1]["STATUS"],"PROVISIONAL")
        self.assertEqual({k: v for k,v in result[-1].items() if k not in ("PAGE","RECIPIENT_NAME_HEX")},
                         {k: v for k,v in sibling.items() if k not in ("PAGE","RECIPIENT_NAME_HEX")})
        again = actual_run([{k: row[k] for k in INPUT_COLUMNS} for row in result])
        self.assertEqual(result, again)

    def test_reader_warning_bridge_preserves_fatal_codes_and_rejects_overflow(self):
        from bulk_salary_only import editor_warning_codes
        self.assertEqual(editor_warning_codes(["INVALID_MULTIFORM_mortgage_claim_count",
                                              "MULTIPAGE_SELECTED_PAGE_REVIEW"]),
                         "INVALID_MULTIFORM_MORTGAGE_CLAIM_COUNT|MULTIPAGE_SELECTED_PAGE_REVIEW")
        self.assertEqual(editor_warning_codes(["CONFLICT_a", "CONFLICT_A"]),
                         "CONFLICT_A")
        self.assertEqual(editor_warning_codes(["INVALID_" + "A"*55 + str(i)
                                               for i in range(5)]),
                         "INVALID_EDITOR_WARNING_OVERFLOW")
        self.assertEqual(editor_warning_codes(["not a code"]),
                         "INVALID_EDITOR_WARNING_METADATA")
        self.assertEqual(editor_warning_codes([]), "")
        self.assertEqual(editor_warning_codes(None), "INVALID_EDITOR_WARNING_METADATA")
        for warning in ("INVALID_EDITOR_WARNING_OVERFLOW",
                        "INVALID_EDITOR_WARNING_METADATA"):
            record = source()
            record["warnings"] = [warning]
            inp, out = self.make_files([data_row(1, record)])
            recalculate_file(inp, out)
            with out.open(encoding="ascii", newline="") as stream:
                result = next(csv.DictReader(stream, delimiter="\t"))
            self.assertEqual(result["STATUS"], "HOLD")
            self.assertEqual(result["REFERENCE_LIMIT"], "")

    def test_mortgage_unverifiable_fields_do_not_reuse_other_mode_amount(self):
        record = source(mortgage=True)
        record["fields"]["mortgage_claim_count"] = 2
        input_file, output = self.make_files([data_row(1, record)])
        recalculate_file(input_file, output)
        with output.open(encoding="ascii", newline="") as stream:
            row = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(row["STATUS"], "HOLD")
        self.assertEqual(row["REFERENCE_LIMIT"], "")
        self.assertEqual(row["FILING_LIMIT"], "")
        self.assertEqual(row["TOTAL_DEDUCTIONS"], "1670000")

    def test_invalid_metadata_and_out_of_order_page_preserve_no_output(self):
        row = data_row(2, source())
        path, output = self.make_files([row])
        with self.assertRaisesRegex(ValueError, "EDIT_PAGE_ORDER_INVALID"):
            recalculate_file(path, output)
        self.assertFalse(output.exists())
        row = data_row(1, source())
        row["EDIT_SOURCE_YEAR"] = "2027"
        path, output = self.make_files([row])
        with self.assertRaisesRegex(ValueError, "EDIT_YEAR_INVALID"):
            recalculate_file(path, output)
        self.assertFalse(output.exists())

    def test_invalid_salary_and_spouse_edits_explain_hold(self):
        first = data_row(1, source())
        first["EDIT_SALARY_GROSS"] = 7_100_000
        second = data_row(2, source())
        second["EDIT_SPOUSE_DEDUCTION_REFERENCE"] = 380_000
        input_file, output = self.make_files([first, second])
        recalculate_file(input_file, output)
        with output.open(encoding="ascii", newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(rows[0]["STATUS"], "HOLD")
        self.assertEqual(rows[0]["REASON"], "EDIT_SALARY_INCOME_MISMATCH")
        self.assertEqual(rows[1]["STATUS"], "HOLD")
        self.assertEqual(rows[1]["REASON"], "EDIT_SPOUSE_DEDUCTION_REVIEW")
        self.assertEqual(rows[0]["REFERENCE_LIMIT"], "")
        self.assertEqual(rows[1]["FILING_LIMIT"], "")
        self.assertEqual(rows[0]["RECIPIENT_NAME_HEX"], first["RECIPIENT_NAME_HEX"])
        self.assertEqual(rows[1]["RECIPIENT_NAME_HEX"], second["RECIPIENT_NAME_HEX"])

    def test_partial_failure_does_not_overwrite_previous_bridge(self):
        """A later invalid person must never truncate an existing batch."""
        folder = TemporaryDirectory(prefix="synthetic_batch_atomic_")
        self.addCleanup(folder.cleanup)
        output = Path(folder.name) / "overview.tsv"
        original = b"PREVIOUS_VALID_BATCH_RETAINED\\n"
        output.write_bytes(original)
        good = {
            "PAGE": 1, "YEAR": 2026, "SALARY_GROSS": 7_000_000,
            "SALARY_INCOME": 5_200_000, "TOTAL_DEDUCTIONS": 1_670_000,
            "SOURCE_TAX": 284_300, "SOCIAL_INSURANCE": 1_000_000,
            "REFERENCE_LIMIT": 90_000, "STATUS": "PROVISIONAL",
            "REASON": "SALARY_ONLY_HYPOTHESIS",
        }
        invalid = {**good, "PAGE": 2, "STATUS": "HOLD",
                   "REASON": "SOURCE_REVIEW_REQUIRED"}
        with self.assertRaisesRegex(ValueError, "HOLD_WITH_REFERENCE_LIMIT"):
            write_batch_bridge([good, invalid], output)
        self.assertEqual(output.read_bytes(), original)
        self.assertEqual(sorted(p.name for p in Path(folder.name).iterdir()),
                         ["overview.tsv"])


    def test_family_category_rebuild_and_local_deduction_rates(self):
        from batch_source_deductions import reviewed_family_details
        values = {
            "dependent_general_count": (380_000, 330_000, 50_000),
            "dependent_special_count": (630_000, 450_000, 180_000),
            "dependent_elderly_count": (480_000, 380_000, 100_000),
            "dependent_cohabiting_elderly_count": (580_000, 450_000, 130_000),
        }
        for key, (income, resident, difference) in values.items():
            with self.subTest(category=key):
                item = source()
                item["fields"][key] = 1
                edited = data_row(1, item)
                if key == "dependent_general_count":
                    edited["EDIT_UNDER23_LIFE_ELIGIBLE_FLAG"] = "0"
                inp, out = self.make_files([edited])
                recalculate_file(inp, out)
                with out.open(encoding="ascii", newline="") as stream:
                    row = next(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(row["TOTAL_DEDUCTIONS"], str(1_670_000 + income))
                self.assertEqual(row["STATUS"], "PROVISIONAL", row["REASON"])
                self.assertNotEqual(row["REFERENCE_LIMIT"], "")
                self.assertEqual(row["REASON"], "EDIT_SCENARIO")
                self.assertEqual(row["SOURCE_TAX"], "284300")
                reviewed = reviewed_family_details(
                    {key: 1, "under23_life_eligible_flag": 0
                     if key == "dependent_general_count" else None}, 2026, 2026)
                self.assertEqual(reviewed["resident"], resident)
                self.assertEqual(reviewed["personal_difference"], 50_000 + difference)

    def test_under23_new_life_requires_review_when_general_age_unknown(self):
        item = source(insurance=120_000)
        item["fields"]["dependent_general_count"] = 1
        initial = data_row(1, item)
        inp, out = self.make_files([initial])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            first = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(first["REASON"], "EDIT_FAMILY_DEDUCTION_REVIEW")
        initial["EDIT_UNDER23_LIFE_ELIGIBLE_FLAG"] = "1"
        confirmed_inp, confirmed_out = self.make_files([initial])
        recalculate_file(confirmed_inp, confirmed_out)
        with confirmed_out.open(encoding="ascii", newline="") as stream:
            confirmed = next(csv.DictReader(stream, delimiter="\t"))
        self.assertNotEqual(confirmed["REASON"], "EDIT_FAMILY_DEDUCTION_REVIEW")
        self.assertEqual(confirmed["TOTAL_DEDUCTIONS"], "2110000")

    def test_small_life_age_unknown_only_when_amounts_equal(self):
        for premium, expected in ((1, "PROVISIONAL"), (20000, "PROVISIONAL"),
                                  (20001, "PROVISIONAL"), (20002, "HOLD"),
                                  (30000, "HOLD")):
            for age in (None, 0, 1):
                item = source()
                item["fields"].update(life_new=premium, dependent_general_count=1)
                if age is not None:
                    item["fields"]["under23_life_eligible_flag"] = age
                first = data_row(1, item)
                inp, out = self.make_files([first, data_row(2, source())])
                recalculate_file(inp, out)
                with out.open(encoding="ascii", newline="") as stream:
                    a, b = list(csv.DictReader(stream, delimiter="\t"))
                self.assertEqual(a["STATUS"], expected if age is None else "PROVISIONAL",
                                 (premium, age, a["REASON"]))
                self.assertEqual(b["STATUS"], "PROVISIONAL")
                self.assertEqual(a["EDIT_UNDER23_LIFE_ELIGIBLE_FLAG"], "" if age is None else str(age))
                if a["STATUS"] == "HOLD":
                    self.assertEqual(a["REASON"], "EDIT_FAMILY_DEDUCTION_REVIEW")
                    self.assertEqual((a["REFERENCE_LIMIT"], a["FILING_LIMIT"]), ("", ""))

    def test_r8_age_unknown_mixed_or_total_cap(self):
        for amounts, expected in ((dict(life_new=10000, life_old=100000), "HOLD"),
                                  (dict(life_new=80000,medical_care=80000,annuity_new=80000),
                                   "PROVISIONAL")):
            item = source()
            item["fields"].update(dependent_general_count=1, **amounts)
            inp, out = self.make_files([data_row(1,item),data_row(2,source())])
            recalculate_file(inp,out)
            with out.open(encoding="ascii",newline="") as stream:
                a,b = list(csv.DictReader(stream,delimiter="\t"))
            self.assertEqual(a["STATUS"],expected,a["REASON"])
            self.assertEqual(b["STATUS"],"PROVISIONAL")
            self.assertEqual(a["EDIT_UNDER23_LIFE_ELIGIBLE_FLAG"], "")
            if expected == "HOLD":
                self.assertEqual(a["REFERENCE_LIMIT"],"")
            else:
                self.assertEqual(a["TOTAL_DEDUCTIONS"],"2170000")

    def test_invalid_family_count_does_not_affect_second_person(self):
        first, second = data_row(1, source()), data_row(2, source())
        first["EDIT_DEPENDENT_SPECIAL_COUNT"] = "31"
        inp, out = self.make_files([first, second])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            rows = list(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(rows[0]["REASON"], "EDIT_FAMILY_DEDUCTION_REVIEW")
        self.assertEqual(rows[0]["REFERENCE_LIMIT"], "")
        self.assertEqual(rows[1]["STATUS"], "PROVISIONAL")
        self.assertEqual(rows[1]["TOTAL_DEDUCTIONS"], "1670000")

    def test_explicit_zero_spouse_fields_do_not_create_false_hold(self):
        item = data_row(1, source())
        item["EDIT_SPOUSE_DEDUCTION_REFERENCE"] = "0"
        item["EDIT_SPOUSE_INCOME_REFERENCE"] = "0"
        item["EDIT_SPOUSE_ELIGIBILITY_FLAG"] = "0"
        inp, out = self.make_files([item])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            row = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(row["TOTAL_DEDUCTIONS"], "1670000")
        self.assertEqual(row["STATUS"], "PROVISIONAL", row["REASON"])
        self.assertNotEqual(row["FILING_LIMIT"], "")

    def test_under16_family_levy_exemption_prevents_false_limit(self):
        example = source()
        example["fields"] = {
            "salary_gross": 2_600_000,
            "salary_reference": 1_740_000,
            "social_insurance": 200_000,
            "income_tax_withheld": 25_500,
            "under16_count": 3,
        }
        inp, out = self.make_files([data_row(1, example)])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            row = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(row["TOTAL_DEDUCTIONS"], "1240000")
        self.assertEqual(row["REFERENCE_LIMIT"], "0")
        self.assertEqual(row["STATUS"], "PROVISIONAL")
        self.assertEqual(row["FILING_LIMIT"], "")

    def test_spouse_edit_uses_distinct_resident_deduction(self):
        record = source()
        record["fields"].update({
            "spouse_deduction_reference": 380_000,
            "spouse_income_reference": 0,
            "spouse_eligibility_flag": 1,
            "income_tax_withheld": 222_000,
        })
        inp, out = self.make_files([data_row(1, record)])
        recalculate_file(inp, out)
        with out.open(encoding="ascii", newline="") as stream:
            actual = next(csv.DictReader(stream, delimiter="\t"))
        self.assertEqual(actual["TOTAL_DEDUCTIONS"], "2050000")
        self.assertEqual(actual["R_RESIDENT_DEDUCTIONS"], "1760000")
        self.assertEqual(actual["STATUS"], "PROVISIONAL", actual["REASON"])

    def test_blank_physical_record_is_not_silently_skipped(self):
        for placement in (1,2,3):
            with self.subTest(placement=placement):
                path,out=self.make_files([data_row(1,source()),data_row(2,source())])
                rows=path.read_bytes().splitlines(keepends=True)
                rows.insert(placement,b"\n")
                path.write_bytes(b"".join(rows))
                with self.assertRaisesRegex(ValueError,"EDIT_ROW_COLUMNS_INVALID"):
                    recalculate_file(path,out)
                self.assertFalse(out.exists())

    def test_final_truncated_columns_are_not_a_complete_record(self):
        path,out=self.make_files([data_row(1,source()),data_row(2,source())])
        rows=path.read_bytes().splitlines()
        rows[-1]=rows[-1].rsplit(b"\t",2)[0]
        path.write_bytes(b"\n".join(rows))
        with self.assertRaisesRegex(ValueError,"EDIT_ROW_COLUMNS_INVALID"):
            recalculate_file(path,out)
        self.assertFalse(out.exists())

    def test_unterminated_quote_never_becomes_an_empty_optional_value(self):
        path,out=self.make_files([data_row(1,source())])
        payload=path.read_bytes().rstrip(b"\n")
        self.assertTrue(payload.endswith(b"\t"))
        path.write_bytes(payload+b'"')
        with self.assertRaisesRegex(ValueError,"EDIT_TSV_SYNTAX_INVALID"):
            recalculate_file(path,out)
        self.assertFalse(out.exists())

    def test_multiline_quoted_cell_is_not_a_single_taxpayer_record(self):
        path,out=self.make_files([data_row(1,source())])
        data=path.read_bytes().replace(b"PDF_TEXT",b'"PDF_\nTEXT"')
        self.assertNotEqual(data,path.read_bytes())
        path.write_bytes(data)
        with self.assertRaisesRegex(ValueError,"EDIT_ROW_COLUMNS_INVALID"):
            recalculate_file(path,out)
        self.assertFalse(out.exists())

    def test_normal_windows_and_unterminated_final_line_are_supported(self):
        for separator,terminal in ((b"\r\n",True),(b"\n",False)):
            with self.subTest(separator=separator,terminal=terminal):
                path,out=self.make_files([data_row(1,source()),data_row(2,source())])
                path.write_bytes(separator.join(path.read_bytes().splitlines()) +
                                 (separator if terminal else b""))
                self.assertEqual(recalculate_file(path,out),2)
                self.assertTrue(out.is_file())

    def test_formula_and_duplicate_columns_are_rejected(self):
        row = data_row(1, source())
        row["EDIT_SALARY_GROSS"] = "=1+2"
        path, output = self.make_files([row])
        with self.assertRaisesRegex(ValueError, "EDIT_NUMERIC_INVALID"):
            recalculate_file(path, output)
        self.assertFalse(output.exists())


class MissingG26SourceGuidance(unittest.TestCase):
    def test_known_g26_missing_only_retains_source_reason(self):
        from bulk_salary_only import REPORT_COLUMNS, source_deduction_guard_tags
        codes=("UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED",
               "UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW","UNSUPPORTED_G26_UNPARSED_AMOUNT")
        for fmt in ("PDF_TEXT","PDF_PAGE_SELECTED","STRUCTURED_JSON"):
            for warning in codes:
                for variant in ("only-g26","other-missing","guarded"):
                    with self.subTest(fmt=fmt,warning=warning,variant=variant), TemporaryDirectory(
                            prefix="synthetic_g26_guidance_") as d:
                        item=source()
                        item["format"]=fmt
                        item["warnings"]=[warning]
                        item["fields"].pop("social_insurance")
                        if variant=="other-missing":
                            item["fields"].pop("salary_reference")
                        if variant=="guarded":
                            item["fields"].update(deductions_reference=1670000,life_deduction_reference=10000)
                            item["source_guard_tags"]=source_deduction_guard_tags(
                                item,"MORTGAGE_LIFE_PREMIUM_REVIEW")
                        src=Path(d)/"edit.tsv";out=Path(d)/"out.tsv";repeat=Path(d)/"repeat.tsv"
                        def write(path, rows):
                            with path.open("x",encoding="ascii",newline="") as handle:
                                writer=csv.DictWriter(handle,fieldnames=INPUT_COLUMNS,delimiter="\t",lineterminator="\n")
                                writer.writeheader();writer.writerows(rows)
                        def read(path):
                            with path.open(encoding="ascii",newline="") as stream:
                                return list(csv.DictReader(stream,delimiter="\t"))
                        write(src,[data_row(1,item),data_row(2,source())])
                        before=src.read_bytes()
                        self.assertEqual(recalculate_file(src,out),2)
                        self.assertEqual(src.read_bytes(),before)
                        rows=read(out);r,normal=rows
                        precise=fmt!="STRUCTURED_JSON" and variant=="only-g26"
                        self.assertEqual(r["STATUS"],"HOLD")
                        self.assertEqual(r["REASON"]=="PDF_G26_INCLUDED_REVIEW",precise)
                        self.assertEqual(r["SOCIAL_INSURANCE"],"")
                        self.assertTrue(all(r[k]=="" for k in ("REFERENCE_LIMIT","FILING_LIMIT",*REPORT_COLUMNS)))
                        self.assertEqual(normal["STATUS"],"PROVISIONAL")
                        write(repeat,[{k:row[k] for k in INPUT_COLUMNS} for row in rows])
                        self.assertEqual(recalculate_file(repeat,Path(d)/"repeat-out.tsv"),2)
                        self.assertEqual(rows,read(Path(d)/"repeat-out.tsv"))


# Keep the warning-boundary regressions in the existing batch test entry.
from test_warning_source_admission import WarningSourceAdmissionTests


def load_tests(loader, tests, pattern):
    # The existing direct Workflow entry now includes the physical source
    # provenance fixture; no Workflow/dependency change.
    if pattern is None:
        from test_g08_source_replay import OriginalG08ReplayTests
        tests.addTests(loader.loadTestsFromTestCase(OriginalG08ReplayTests))
        from test_legacy_g08_marker import LegacyG08MarkerTests
        tests.addTests(loader.loadTestsFromTestCase(LegacyG08MarkerTests))
    return tests


if __name__ == "__main__":
    from test_batch_recalculate_create_only import BatchEditPublishTests
    from test_recovered_input_boundaries import RecoveredInputBoundaries
    unittest.main(verbosity=2)
