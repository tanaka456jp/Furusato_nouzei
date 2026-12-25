"""No customer inputs; exercise the real manual TSV in/out and guarded reason."""
import csv
import re
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from batch_manual_edit import (INPUT_COLUMNS, evidence_from_edit, evaluated_row,
                               recalculate_file, reconstruct_total)
from bulk_salary_only import (COLUMNS, REPORT_COLUMNS, EDIT_COLUMNS, write_batch_bridge,
                              year_order_diagnostic_warnings_clear)
from test_batch_manual_edit import source, data_row


CODE = "EDIT_SOURCE_YEAR_AFTER_TARGET"


class EditYearDiagnosticTests(unittest.TestCase):
    def exercise(self, rows):
        with TemporaryDirectory() as tmp:
            i, o = (Path(tmp)/s for s in ("in.tsv", "out.tsv"))
            with i.open("w", encoding="ascii", newline="") as f:
                w = csv.DictWriter(f, INPUT_COLUMNS, delimiter="\t", lineterminator="\n")
                w.writeheader()
                w.writerows(rows)
            self.assertEqual(recalculate_file(i, o), len(rows))
            with o.open(encoding="ascii", newline="") as f:
                return list(csv.DictReader(f, delimiter="\t"))

    def test_real_recalc_uses_reason_only_on_affected_row(self):
        for housing in (False, True):
            for pos in range(3):
                inp = [data_row(i, source(mortgage=housing)) for i in (1, 2, 3)]
                controls = self.exercise(inp)
                self.assertTrue(all(r["STATUS"] == "PROVISIONAL" for r in controls))
                inp[pos]["EDIT_TARGET_YEAR"] = 2025
                rows = self.exercise(inp)
                self.assertEqual(rows[pos]["REASON"], CODE)
                self.assertEqual(rows[pos]["STATUS"], "HOLD")
                for field in REPORT_COLUMNS + ("FILING_LIMIT", "REFERENCE_LIMIT",
                                               "FILING_TRIAL_DONATION", "FILING_TRIAL_BURDEN"):
                    self.assertEqual(rows[pos][field], "")
                for ix in range(3):
                    if ix != pos:
                        self.assertEqual(rows[ix], controls[ix])
                inp[pos]["EDIT_TARGET_YEAR"] = 2026
                self.assertEqual(self.exercise(inp), controls)

    def test_generic_problem_not_mislabelled_even_for_reverse_years(self):
        raw = [data_row(i, source()) for i in (1, 2, 3)]
        controls = self.exercise(raw)
        raw[1]["EDIT_TARGET_YEAR"] = 2025
        for warning in ("INVALID_TEST", "CONFLICT_SOCIAL_INSURANCE",
                        "AMBIGUOUS_TEST", "UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW",
                        "YEAR_NOT_APPROVED", "YEAR_NOT_APPROVED_EXTRA",
                        "INCOMPLETE_OR_UNVERIFIED|CONFLICT_TEST",
                        "INVALID_EDITOR_WARNING_METADATA", "INVALID_EDITOR_WARNING_OVERFLOW"):
            raw[1]["EDIT_WARNINGS"] = warning
            rows = self.exercise(raw)
            out = rows[1]
            self.assertEqual((out["STATUS"], out["REASON"]),
                             ("HOLD", "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW"))
            self.assertEqual(out["REFERENCE_LIMIT"], "")
            self.assertEqual((rows[0], rows[2]), (controls[0], controls[2]))
        for warning in ("", "MULTIPAGE_SELECTED_PAGE_REVIEW",
                        "INCOMPLETE_OR_UNVERIFIED|MULTIPAGE_SELECTED_PAGE_REVIEW"):
            raw[1]["EDIT_WARNINGS"] = warning
            rows = self.exercise(raw)
            self.assertEqual(rows[1]["REASON"], CODE)
            self.assertEqual((rows[0], rows[2]), (controls[0], controls[2]))

    def test_inconsistent_diagnostic_cannot_be_serialized(self):
        raw = {k:str(v) for k,v in data_row(1, source()).items()}
        raw["EDIT_TARGET_YEAR"] = "2025"
        e, t = evidence_from_edit(raw)
        row = evaluated_row(1, raw["RECIPIENT_NAME_HEX"], e, t, reconstruct_total(e, t))
        self.assertEqual(row["REASON"], CODE)
        normal = {k:str(v) for k,v in data_row(1, source()).items()}
        normal_e, normal_t = evidence_from_edit(normal)
        control = evaluated_row(1, normal["RECIPIENT_NAME_HEX"], normal_e, normal_t,
                                reconstruct_total(normal_e, normal_t))
        invalid = [{**row, "STATUS":"PROVISIONAL"}, {**row, "EDIT_SOURCE_YEAR":2025},
                   {**row, "EDIT_TARGET_YEAR":2026}, {**row, "YEAR":2026}]
        for key in ("YEAR", "EDIT_SOURCE_YEAR", "EDIT_TARGET_YEAR"):
            for value in (float(row[key]), str(row[key]), True, None, ""):
                invalid.append({**row, key:value})
        for warnings in (None, [], 1, "|", "OK||OTHER", "OK|", "|OK",
                         "a", "OK;OTHER", "OKＡ", "A"*65,
                         "|".join(["A"*64]*4),
                         "INVALID_A", "CONFLICT_A", "AMBIGUOUS_A", "UNSUPPORTED_A",
                         "YEAR_NOT_APPROVED", "YEAR_NOT_APPROVED_2027",
                         "OK|UNSUPPORTED_TEST", "INVALID_EDITOR_WARNING_OVERFLOW"):
            self.assertFalse(year_order_diagnostic_warnings_clear(warnings), warnings)
            invalid.append({**row, "EDIT_WARNINGS":warnings})
        for warnings in ("", "INCOMPLETE_OR_UNVERIFIED", "OK|A0_", "A"*64):
            self.assertTrue(year_order_diagnostic_warnings_clear(warnings))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)/"keep.tsv"
            write_batch_bridge([control], out)
            saved = out.read_bytes()
            for altered in invalid:
                with self.subTest(altered=altered["REASON"]):
                    with self.assertRaisesRegex(ValueError, "INVALID_EDIT_YEAR_ORDER_DIAGNOSTIC"):
                        write_batch_bridge([control, {**altered,"PAGE":2}], out)
                    self.assertEqual(out.read_bytes(), saved)
                    with self.assertRaisesRegex(ValueError, "INVALID_EDIT_YEAR_ORDER_DIAGNOSTIC"):
                        write_batch_bridge([control, {**altered,"PAGE":2}], Path(tmp)/"never.tsv")
                    self.assertFalse((Path(tmp)/"never.tsv").exists())
            with self.assertRaisesRegex(ValueError, "INVALID_EDIT_YEAR_ORDER_DIAGNOSTIC"):
                write_batch_bridge([{k:row[k] for k in COLUMNS}], out)
            self.assertEqual(out.read_bytes(), saved)
            write_batch_bridge([control,{**row,"PAGE":2}], out)
            before = list(csv.DictReader(saved.decode("ascii").splitlines(), delimiter="\t"))
            after = list(csv.DictReader(out.read_text().splitlines(), delimiter="\t"))
            self.assertEqual(before, after[:1])
            self.assertEqual(after[1]["REASON"], CODE)

    def test_vba_has_fail_closed_label_and_checks_before_render(self):
        src = (Path(__file__).resolve().parents[1]/"vba"/"TaxLawUpdater.bas").read_text()
        guard = src.index('If CStr(pieces(9)) = "' + CODE + '" Then')
        exit_guard = src.index('        End If', guard)
        part = src[guard:exit_guard]
        self.assertIn('If status <> "HOLD" Or Not withEdit Then', part)
        self.assertIn('pieces(20) <> "2026" Or pieces(21) <> "2025" Or pieces(1) <> "2025"', part)
        self.assertIn('If Not BatchYearOrderWarningClear(CStr(pieces(24))) Then', part)
        self.assertEqual(part.count("Err.Raise"), 3)
        fn = src.split("Private Function BatchYearOrderWarningClear", 1)[1].split("End Function", 1)[0]
        for prefix in ("INVALID_", "CONFLICT_", "AMBIGUOUS_", "UNSUPPORTED_", "YEAR_NOT_APPROVED"):
            self.assertIn(f'"{prefix}"', fn)
        self.assertIn('If Len(source) > 250 Then Exit Function', fn)
        self.assertIn('If Len(code) = 0 Or Len(code) > 64 Or code Like "*[!A-Z0-9_]*" Then Exit Function', fn)
        self.assertIn('StrComp(Left$(code, Len(CStr(prefix))), CStr(prefix), vbBinaryCompare) = 0 Then Exit Function', fn)
        self.assertLess(exit_guard, src.index('record(11) = BatchReasonLabel', guard))
        self.assertIn('原票年・対象年を確認し再計算', src.split('Case "' + CODE + '"')[1].split('Case ')[0])
        # Parse each actual legacy/expanded/trial column schema. Header and
        # row-width validation must precede indexing warning metadata.
        block = lambda name: src.split("Private Function " + name + "()", 1)[1].split("End Function", 1)[0]
        legacy = re.findall(r'"(EDIT_[A-Z0-9_]+)"', block("BatchEditFieldHeaderLegacy"))
        expanded = legacy + re.findall(r'"(EDIT_[A-Z0-9_]+)"', block("BatchEditFieldHeader"))
        trial = expanded + re.findall(r'"(EDIT_[A-Z0-9_]+)"', block("BatchEditFieldHeaderTrial"))
        self.assertEqual([len(s) for s in (legacy, expanded, trial)], [27, 32, 33])
        self.assertEqual(trial, list(EDIT_COLUMNS))
        self.assertIn("BatchEditFieldHeaderLegacy() & vbTab", block("BatchEditFieldHeader"))
        self.assertIn("BatchEditFieldHeader() & vbTab", block("BatchEditFieldHeaderTrial"))
        for cols in (legacy, expanded, trial):
            self.assertEqual([(len(COLUMNS)+len(REPORT_COLUMNS)+2+cols.index(k))
                              for k in ("EDIT_SOURCE_YEAR", "EDIT_TARGET_YEAR", "EDIT_WARNINGS")],
                             [20, 21, 24])
        loader = src.index("Public Function LoadBatchFromTsv")
        self.assertLess(src.index("If UBound(pieces)", loader), guard)
        self.assertLess(part.index("Not withEdit Then"), part.index("pieces(20)"))
