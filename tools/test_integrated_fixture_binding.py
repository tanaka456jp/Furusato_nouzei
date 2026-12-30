"""Offline metadata/packaging checks only, with no real workbook or Excel runtime."""
import hashlib
import json
import os
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest.mock import patch
from zipfile import BadZipFile, ZipFile

from openpyxl import Workbook, load_workbook

from integrated_excel_review import BASE_TITLE, MARKER, RESEARCH_SHEETS, RESEARCH_FORMULA_ANCHORS, bind_fixtures

HEAD = "a" * 40
RUN = "44000000000"
ATTEMPT = "2"
SPECS = (
    ("expected.json", "research.xlsx", "direct-taxable-excel-research/v1", {"cases": 30}),
    ("salary-expected.json", "salary.xlsx", "source-free-salary-research/v1",
     {"cases": 52, "returnCases": 12, "housingCases": 24, "comparisonCases": 48}),
)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fake_direct_case(index):
    return {"cells": {"B4":2026,"B5":"同額","B9":index,"B10":10,"C9":None,"C10":None,
                      "B14":1000,"B15":0,"B16":0,"B17":"照合済","B19":0,
                      "B26":"標準市町村","B27":2000},
            "expected": dict.fromkeys(("B29","B30","B31","B48","B49"),0),
            "grid": {"B52":"総合＋一般長期","B53":1000,"B54":3,"B55":100,"B57":None},
            "ordinaryGrid": {"B52":"総合課税内のみ","B53":1000,"B54":3,"B55":100,"B57":None}}


def fake_case(group, index):
    if group == "returnCases":
        return {"year": 2026, "municipality": "standard", "donation": index + 1000,
                "expected": {"B56":0,"B65":0,"B66":0,"B67":index}}
    case = {"cells": {"B4": 2026, "B5": index}}
    if group == "cases":
        cells = dict.fromkeys("B4 B5 B6 B7 B8 D4 D5 D6 D7 D8 D9 D13 D14 D15 D16 D17 D18 D19 D20 D22 D23 B51 B52 B53 B54".split(),0)
        cells.update(B4=2026,B5=index,B7="標準市町村",B8="照合済",D4="なし",D20="対象外",B51="なし",B54="ワンストップ")
        return {"cells":cells,"expected":dict.fromkeys(("B13","B14","B15","B16","B17","B18","B19"),0)}
    if group in ("housingCases", "comparisonCases"):
        case["cells"].update({"B6": 0, "B7": "標準市町村", "B53": 0, "B63": 1000})
        case["housing"] = {"B4": 200000, "B5": 2022, "B6": "通常", "B7": "照合済"}
        if group == "comparisonCases":
            case["housing"].update({"B38": 5, "B39": "なし", "B40": "なし", "B41": "照合済"})
    if group == "housingCases":
        fields = {f"{c}{r}" for c in ("B","C") for r in range(13,21)}
        fields.update(f"B{r}" for r in (*range(23,28), *range(54,58)))
        case["expected"] = dict.fromkeys(fields, index)
    elif group == "comparisonCases":
        case["expected"] = {"B43":index,"B44":index,"B45":0,"B46":"同額"}
    return case


class IntegratedFixtureBindingTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.workbook = self.root / "Furusato_nouzei.xlsm"
        self.make_workbook()
        for manifest, bookname, schema, groups in SPECS:
            source = self.root / bookname
            source.write_bytes(bookname.encode())
            (self.root / manifest).write_text(json.dumps({
                "schema": schema, "sourceSha": HEAD, "runId": RUN, "runAttempt": ATTEMPT,
                "syntheticOnly": True, "release": "HOLD",
                "bookSha256": digest(source),
                **{group: [fake_direct_case(i) if manifest=="expected.json" else fake_case(group,i)
                           for i in range(count)] for group, count in groups.items()},
            }), encoding="utf-8")

    def make_workbook(self, title=BASE_TITLE + " " + MARKER, vba=None, states=None, omit_formula=None):
        if vba is None:
            vba = (b"synthetic fixture marker, not executable",)
        book = Workbook()
        book.active.title = "操作画面"
        book.active["A1"] = title
        for name in RESEARCH_SHEETS:
            sheet = book.create_sheet(name)
            sheet.sheet_state = (states or {}).get(name, "hidden" if name == "研究探索明細" else "visible")
            for address in RESEARCH_FORMULA_ANCHORS[name]:
                sheet[address] = 0 if (name, address) == omit_formula else "=1+1"
        book.save(self.workbook)
        book.close()
        with ZipFile(self.workbook, "a") as zipped, warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Duplicate name:.*")
            for project in vba:
                zipped.writestr("xl/vbaProject.bin", project)

    def test_values_only_formula_anchor_cannot_bind(self):
        self.make_workbook(omit_formula=("住宅併用・研究", "B43"))
        with self.assertRaisesRegex(ValueError, "RESEARCH_FORMULA_REQUIRED"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_duplicate_non_macro_package_parts_never_bind(self):
        for member in ("xl/workbook.xml", "xl/worksheets/sheet1.xml",
                       "xl/_rels/workbook.xml.rels"):
            with self.subTest(member=member):
                self.make_workbook()
                with ZipFile(self.workbook, "a") as zipped, warnings.catch_warnings():
                    warnings.filterwarnings("ignore", message="Duplicate name:.*")
                    zipped.writestr(member, zipped.read(member))
                with patch("integrated_excel_review.load_workbook") as read:
                    with self.assertRaisesRegex(ValueError, "INTEGRATION_DUPLICATE_PACKAGE_MEMBER"):
                        self.bind()
                    read.assert_not_called()
                self.assertEqual(self.outputs(), [])

    def test_salary_case_requires_complete_input_fields(self):
        data = json.loads((self.root / "salary-expected.json").read_text())
        del data["cases"][0]["cells"]["D20"]
        self.change_salary(cases=data["cases"])
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_SALARY_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_salary_case_does_not_coerce_input_types(self):
        data = json.loads((self.root / "salary-expected.json").read_text())
        data["cases"][0]["cells"]["B53"] = "0"
        self.change_salary(cases=data["cases"])
        with self.assertRaisesRegex(ValueError, "INVALID_SALARY_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_salary_case_requires_expected_zero_as_a_number(self):
        data = json.loads((self.root / "salary-expected.json").read_text())
        data["cases"][0]["expected"]["B19"] = False
        self.change_salary(cases=data["cases"])
        with self.assertRaisesRegex(ValueError, "INVALID_SALARY_RETURN_EXPECTED"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_return_case_requires_all_expected_comparisons(self):
        data = json.loads((self.root / "salary-expected.json").read_text())
        del data["returnCases"][0]["expected"]["B67"]
        self.change_salary(returnCases=data["returnCases"])
        with self.assertRaisesRegex(ValueError, "INVALID_SALARY_RETURN_EXPECTED"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_matching_but_malformed_source_sha_never_binds(self):
        for value in ("a" * 39, "A" * 40, "0" * 39 + "z"):
            with self.subTest(value=value):
                self.reject_bad_identity("sourceSha", "GITHUB_SHA", value, "SOURCE_SHA_REQUIRED")

    def test_matching_but_noncanonical_run_id_never_binds(self):
        for value in ("0", "044000000000", "+4", "４"):
            with self.subTest(value=value):
                self.reject_bad_identity("runId", "GITHUB_RUN_ID", value, "RUN_ID_REQUIRED")

    def reject_bad_identity(self, key, environment, value, expected):
        for manifest, *_ in SPECS:
            path = self.root / manifest
            data = json.loads(path.read_text(encoding="utf-8"))
            defaults = {"sourceSha": HEAD, "runId": RUN}
            data.update(defaults | {key: value})
            path.write_text(json.dumps(data), encoding="utf-8")
        env = {"GITHUB_SHA": HEAD, "GITHUB_RUN_ID": RUN, "GITHUB_RUN_ATTEMPT": ATTEMPT}
        with patch.dict(os.environ, env | {environment: value}):
            with self.assertRaisesRegex(ValueError, expected):
                bind_fixtures(self.root, self.workbook)
        self.assertEqual(self.outputs(), [])

    def test_marker_without_exact_review_title_cannot_bind(self):
        for wrong in (MARKER, "別バージョン " + MARKER, BASE_TITLE + " " + MARKER + " (copy)"):
            with self.subTest(wrong=wrong):
                for path in self.outputs():
                    path.unlink()
                self.make_workbook(title=wrong)
                with self.assertRaisesRegex(ValueError, "WRONG_WORKBOOK_SCOPE"):
                    self.bind()
                self.assertEqual(self.outputs(), [])

    def test_ambiguous_or_empty_macro_entry_cannot_bind(self):
        for projects in ((b"first", b"second"), (b"",)):
            with self.subTest(projects=projects):
                for path in self.outputs():
                    path.unlink()
                self.make_workbook(vba=projects)
                with self.assertRaisesRegex(ValueError, "VBA_PROJECT_AMBIGUOUS_OR_EMPTY"):
                    self.bind()
                self.assertEqual(self.outputs(), [])

    def test_vba_project_is_checked_for_zip_integrity_before_binding(self):
        original = ZipFile.open
        def broken_archive_handle(book, member, *args, **kwargs):
            if getattr(member, "filename", member) == "xl/vbaProject.bin":
                raise BadZipFile("synthetic storage corruption")
            return original(book, member, *args, **kwargs)
        with patch.object(ZipFile, "open", broken_archive_handle):
            with self.assertRaisesRegex(ValueError, "INTEGRATION_VBA_PROJECT_DAMAGED"):
                self.bind()
        self.assertEqual(self.outputs(), [])

    def test_review_project_size_limit_uses_stream_metadata(self):
        with patch("integrated_excel_review.MAX_REVIEW_VBA_BYTES", 1):
            with self.assertRaisesRegex(ValueError, "INTEGRATION_VBA_PROJECT_TOO_LARGE"):
                self.bind()
        self.assertEqual(self.outputs(), [])

    def test_visible_research_grid_cannot_bind_despite_exact_title(self):
        self.make_workbook(states={"研究探索明細":"visible"})
        with self.assertRaisesRegex(ValueError, "RESEARCH_SHEET_VISIBILITY"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_unavailable_salary_sheet_cannot_bind_despite_exact_title(self):
        self.make_workbook(states={"給与年収・研究":"veryHidden"})
        with self.assertRaisesRegex(ValueError, "RESEARCH_SHEET_VISIBILITY"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_bound_workbook_requires_no_external_book_references(self):
        opened=[]
        def read_with_cached_link(*args, **kwargs):
            self.assertTrue(kwargs["keep_links"])
            book=load_workbook(*args, **kwargs)
            opened.append(book)
            # Simulate cached metadata only; no external file, URL or payload.
            book._external_links.append(object())
            return book
        with patch("integrated_excel_review.load_workbook", side_effect=read_with_cached_link):
            with self.assertRaisesRegex(ValueError,"INTEGRATION_EXTERNAL_WORKBOOK_LINKS"):
                self.bind()
        self.assertEqual(len(opened),1)
        self.assertEqual(self.outputs(),[])

    def bind(self):
        with patch.dict(os.environ, {"GITHUB_SHA": HEAD, "GITHUB_RUN_ID": RUN, "GITHUB_RUN_ATTEMPT": ATTEMPT}):
            bind_fixtures(self.root, self.workbook)

    def change_salary(self, **changes):
        path = self.root / "salary-expected.json"
        data = json.loads(path.read_text())
        data.update(changes)
        path.write_text(json.dumps(data))

    def outputs(self):
        return list(self.root.glob("integrated-*.json"))

    def test_missing_housing_input_cannot_inherit_previous_case_value(self):
        data = json.loads((self.root / "salary-expected.json").read_text(encoding="utf-8"))
        del data["housingCases"][0]["cells"]["B63"]
        self.change_salary(housingCases=data["housingCases"])
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_HOUSING_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_comparison_control_cell_cannot_be_missing_or_replaced(self):
        data = json.loads((self.root / "salary-expected.json").read_text(encoding="utf-8"))
        cells = data["comparisonCases"][0]["housing"]
        cells["B42"] = cells.pop("B41")
        self.change_salary(comparisonCases=data["comparisonCases"])
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_HOUSING_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_missing_housing_result_cannot_drop_a_windows_assertion(self):
        path = self.root / "salary-expected.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["housingCases"][0]["expected"]["B55"]
        self.change_salary(housingCases=data["housingCases"])
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_EXPECTED_RESULTS"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_missing_comparison_expectation_is_not_explicit_null(self):
        path = self.root / "salary-expected.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        del data["comparisonCases"][0]["expected"]
        self.change_salary(comparisonCases=data["comparisonCases"])
        with self.assertRaisesRegex(ValueError, "MISSING_EXPECTED_RESULTS"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_explicit_null_comparison_preserves_gated_case(self):
        path = self.root / "salary-expected.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["comparisonCases"][0]["expected"] = None
        self.change_salary(comparisonCases=data["comparisonCases"])
        self.bind()
        self.assertEqual(len(self.outputs()), 2)

    def test_integer_precision_loss_never_binds_inputs_or_expected_outputs(self):
        # The PowerShell reader casts these fields to double. JSON integers
        # differing by one can become identical after that conversion.
        cases = (
            ("expected.json", "cases", "cells", "B9", "INVALID_DIRECT_CASE"),
            ("expected.json", "cases", "expected", "B29", "INVALID_DIRECT_CASE"),
            ("expected.json", "cases", "grid", "B53", "INVALID_DIRECT_CASE"),
            ("expected.json", "cases", "ordinaryGrid", "B55", "INVALID_DIRECT_CASE"),
            ("salary-expected.json", "cases", "cells", "B5", "INVALID_SALARY_INPUT"),
            ("salary-expected.json", "cases", "expected", "B13", "INVALID_SALARY_RETURN_EXPECTED"),
            ("salary-expected.json", "returnCases", None, "year", "INVALID_CASE_INPUT"),
            ("salary-expected.json", "returnCases", None, "donation", "INVALID_CASE_INPUT"),
            ("salary-expected.json", "returnCases", "expected", "B56", "INVALID_SALARY_RETURN_EXPECTED"),
            ("salary-expected.json", "housingCases", "cells", "B5", "INVALID_HOUSING_INPUT_TYPE"),
            ("salary-expected.json", "housingCases", "housing", "B4", "INVALID_HOUSING_INPUT_TYPE"),
            ("salary-expected.json", "housingCases", "expected", "B23", "INVALID_EXPECTED_RESULTS"),
            ("salary-expected.json", "comparisonCases", "cells", "B5", "INVALID_HOUSING_INPUT_TYPE"),
            ("salary-expected.json", "comparisonCases", "housing", "B38", "INVALID_HOUSING_INPUT_TYPE"),
            ("salary-expected.json", "comparisonCases", "expected", "B43", "INVALID_EXPECTED_RESULTS"),
        )
        for manifest, group, section, key, reason in cases:
            path = self.root / manifest
            original = path.read_text(encoding="utf-8")
            for value in (2**53+1, -(2**53+1), 10**400):
                with self.subTest(group=group, section=section, key=key, value=value):
                    data = json.loads(original)
                    row = data[group][0]
                    target = row if section is None else row[section]
                    target[key] = value
                    path.write_text(json.dumps(data), encoding="utf-8")
                    try:
                        with self.assertRaisesRegex(ValueError, reason):
                            self.bind()
                        self.assertEqual(self.outputs(), [])
                    finally:
                        path.write_text(original, encoding="utf-8")
                        for output in self.outputs():
                            output.unlink()

    def test_exact_double_boundary_and_fraction_still_bind(self):
        path = self.root / "expected.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["cases"][0]["cells"]["B9"] = 2**53
        data["cases"][1]["cells"]["B9"] = 2**53+2
        data["cases"][2]["cells"]["B9"] = 0.25
        path.write_text(json.dumps(data), encoding="utf-8")
        self.bind()
        self.assertEqual(len(self.outputs()), 2)

    def test_numeric_spelling_does_not_turn_duplicate_into_a_distinct_case(self):
        path = self.root / "expected.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["cases"][1]["cells"]["B9"] = float(data["cases"][0]["cells"]["B9"])
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CASE_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_duplicate_return_inputs_cannot_replace_distinct_coverage(self):
        p = self.root / "salary-expected.json"
        rows = json.loads(p.read_text())["returnCases"]
        rows[1] = dict(reversed(list(rows[0].items())))
        rows[1]["expected"] = {**rows[0]["expected"], "B56": 999}
        self.change_salary(returnCases=rows)
        with self.assertRaisesRegex(ValueError, "DUPLICATE_CASE_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_missing_comparison_input_is_rejected_before_either_write(self):
        p = self.root / "salary-expected.json"
        rows = json.loads(p.read_text())["comparisonCases"]
        del rows[0]["housing"]
        self.change_salary(comparisonCases=rows)
        with self.assertRaisesRegex(ValueError, "MISSING_CASE_INPUT"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_pinned_workbook_snapshot_is_read_and_hashed_once(self):
        staged = self.workbook.read_bytes()
        required = digest(self.workbook)
        original = Path.read_bytes
        calls = []
        def observe(path):
            if path == self.workbook:
                calls.append(path)
                return staged
            return original(path)
        def inspect_snapshot(stream, **kwargs):
            self.assertTrue(hasattr(stream, "getvalue"))
            self.assertEqual(stream.getvalue(), staged)
            return load_workbook(stream, **kwargs)
        with patch.object(Path, "read_bytes", observe):
            with patch("integrated_excel_review.load_workbook", side_effect=inspect_snapshot):
                self.bind()
        self.assertEqual(len(calls), 1)
        for path in self.outputs():
            self.assertEqual(json.loads(path.read_text())["bookSha256"], required)

    def test_previous_attempt_in_same_run_leaves_no_integrated_evidence(self):
        self.change_salary(runAttempt="1")
        with self.assertRaisesRegex(ValueError, "PROVENANCE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_missing_or_nonnumeric_current_attempt_fails_closed(self):
        for bad in ("", "0", "02", "２", "-1"):
            with self.subTest(attempt=bad), patch.dict(os.environ, {"GITHUB_SHA": HEAD,
                    "GITHUB_RUN_ID": RUN, "GITHUB_RUN_ATTEMPT": bad}):
                with self.assertRaisesRegex(ValueError, "RUN_ATTEMPT_REQUIRED"):
                    bind_fixtures(self.root, self.workbook)
                self.assertEqual(self.outputs(), [])

    def test_numeric_attempt_in_manifest_is_not_an_exact_string(self):
        self.change_salary(runAttempt=2)
        with self.assertRaisesRegex(ValueError, "PROVENANCE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_mismatched_second_run_leaves_no_first_binding(self):
        self.change_salary(runId="44000000001")
        with self.assertRaisesRegex(ValueError, "PROVENANCE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_object_with_correct_count_is_not_a_case_array(self):
        self.change_salary(cases={str(i): {} for i in range(52)})
        with self.assertRaisesRegex(ValueError, "PROVENANCE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_incomplete_salary_groups_leave_no_integrated_files(self):
        salary = self.root / "salary-expected.json"
        original = salary.read_text()
        for group, count in SPECS[1][3].items():
            if group == "cases":
                continue
            cases = json.loads(original)[group]
            for malformed in (None, cases[:-1], {"count": count}, [False] + cases[1:]):
                with self.subTest(group=group, bad_type=type(malformed).__name__):
                    for generated in self.outputs():
                        generated.unlink()
                    salary.write_text(original)
                    self.change_salary(**{group: malformed})
                    with self.assertRaisesRegex(ValueError, "PROVENANCE"):
                        self.bind()
                    self.assertEqual(self.outputs(), [])

    def test_ambiguous_or_nonstandard_json_cannot_be_bound(self):
        salary = self.root / "salary-expected.json"
        original = salary.read_text()
        for raw, reason in (
            ('{"release":"PASS",' + original[1:], "DUPLICATE_FIELD"),
            (original.replace('"B5": 0', '"B5": false, "B5": 0', 1),
             "DUPLICATE_FIELD"),
            (original.replace('"B5": 0', '"B5": NaN', 1), "NONFINITE_NUMBER"),
            (original.replace('"B5": 0', '"B5": Infinity', 1), "NONFINITE_NUMBER"),
        ):
            with self.subTest(reason=reason, prefix=raw[:35]):
                for output in self.outputs():
                    output.unlink()
                salary.write_text(raw)
                with self.assertRaisesRegex(ValueError, reason):
                    self.bind()
                self.assertEqual(self.outputs(), [])
                self.assertEqual(salary.read_text(), raw)

    def test_existing_second_binding_is_not_changed_or_supplemented(self):
        existing = self.root / "integrated-salary-expected.json"
        existing.write_bytes(b"earlier binding")
        with self.assertRaises(FileExistsError):
            self.bind()
        self.assertEqual(self.outputs(), [existing])
        self.assertEqual(existing.read_bytes(), b"earlier binding")

    def test_second_serialization_failure_publishes_neither_file(self):
        import json
        original_dump = json.dump
        call_count = 0

        def fail_second(obj, out, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 2:
                out.write('{"partial":')
                raise OSError("synthetic second serialization I/O failure")
            return original_dump(obj, out, **kwargs)

        with patch("integrated_excel_review.json.dump", side_effect=fail_second):
            with self.assertRaisesRegex(OSError, "synthetic second"):
                self.bind()
        self.assertEqual(call_count, 2)
        self.assertEqual(self.outputs(), [])
        self.assertEqual(list(self.root.glob(".integrated-binding-*")), [])
        self.bind()
        self.assertEqual(len(self.outputs()), 2)

    def test_second_publication_conflict_preserves_competing_file(self):
        original_link = os.link
        competing = self.root / "integrated-salary-expected.json"

        def race(source, target):
            if target == competing:
                target.write_bytes(b"other owner")
            return original_link(source, target)

        with patch("integrated_excel_review.os.link", side_effect=race):
            with self.assertRaises(FileExistsError):
                self.bind()
        self.assertEqual(self.outputs(), [competing])
        self.assertEqual(competing.read_bytes(), b"other owner")
        self.assertEqual(list(self.root.glob(".integrated-binding-*")), [])

    def test_housing_expected_numeric_types_not_excel_coercions(self):
        path = self.root / "salary-expected.json"
        original = json.loads(path.read_text())
        for value in (True, "100", {}, 10**400):
            with self.subTest(kind=type(value)):
                self.assertEqual(self.outputs(), [])
                data = json.loads(json.dumps(original))
                data["housingCases"][0]["expected"]["B23"] = value
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "INVALID_EXPECTED_RESULTS"):
                    self.bind()
                self.assertEqual(self.outputs(), [])

    def test_housing_input_invalid_scalar_types_cannot_reach_excel(self):
        path = self.root / "salary-expected.json"
        original = json.loads(path.read_text())
        probes = [
            ("housingCases", "cells", "B53", None),
            ("housingCases", "cells", "B5", "2500000"),
            ("housingCases", "housing", "B4", False),
            ("comparisonCases", "housing", "B38", True),
            ("comparisonCases", "housing", "B41", []),
        ]
        for group, section, key, value in probes:
            with self.subTest(section=section, key=key):
                self.assertEqual(self.outputs(), [])
                data = json.loads(json.dumps(original))
                data[group][0][section][key] = value
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "INVALID_HOUSING_INPUT_TYPE"):
                    self.bind()
                self.assertEqual(self.outputs(), [])

    def test_housing_explicit_blank_result_remains_supported(self):
        path = self.root / "salary-expected.json"
        data = json.loads(path.read_text())
        data["housingCases"][0]["expected"]["B57"] = None
        path.write_text(json.dumps(data), encoding="utf-8")
        self.bind()
        generated = json.loads((self.root / "integrated-salary-expected.json").read_text())
        self.assertIsNone(generated["housingCases"][0]["expected"]["B57"])

    def test_direct_missing_expectation_does_not_silently_become_zero(self):
        path = self.root / "expected.json"
        data = json.loads(path.read_text())
        del data["cases"][0]["expected"]["B49"]
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_DIRECT_CASE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_direct_missing_fallback_grid_cannot_bind(self):
        path = self.root / "expected.json"
        data = json.loads(path.read_text())
        del data["cases"][0]["ordinaryGrid"]["B57"]
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "INCOMPLETE_DIRECT_CASE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_direct_expected_boolean_cannot_be_coerced(self):
        path = self.root / "expected.json"
        data = json.loads(path.read_text())
        data["cases"][0]["expected"]["B48"] = True
        path.write_text(json.dumps(data))
        with self.assertRaisesRegex(ValueError, "INVALID_DIRECT_CASE"):
            self.bind()
        self.assertEqual(self.outputs(), [])

    def test_two_valid_bindings_identify_same_pinned_workbook_and_keep_hold(self):
        raw = [digest(self.root / spec[0]) for spec in SPECS]
        self.bind()
        self.assertEqual(len(self.outputs()), 2)
        for i, (manifest, bookname, _, groups) in enumerate(SPECS):
            with self.subTest(manifest=manifest):
                output = json.loads((self.root / ("integrated-" + manifest)).read_text())
                self.assertEqual(output["bookSha256"], digest(self.workbook))
                self.assertEqual(output["standaloneBookSha256"], digest(self.root / bookname))
                self.assertEqual((output["runId"], output["sourceSha"], output["release"]),
                                 (RUN, HEAD, "HOLD"))
                self.assertTrue(output["integratedReview"])
                self.assertEqual(output["runAttempt"], ATTEMPT)
                for group, count in groups.items():
                    self.assertEqual(len(output[group]), count)
                self.assertEqual(digest(self.root / manifest), raw[i])


if __name__ == "__main__":
    unittest.main(verbosity=2)
