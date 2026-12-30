"""Stage a synthetic integrated Excel/VBA review kit; never a release package.

Inputs come only from the versioned baseline and research code. The standard
build and release paths are unchanged. No reader executable is copied/run.
"""
import argparse
import hashlib
import json
from math import isfinite
import os
import re
import shutil
from tempfile import TemporaryDirectory
from io import BytesIO
from pathlib import Path
from zipfile import BadZipFile, ZipFile
from zlib import error as decompression_error
from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parents[1]
RESEARCH_SHEETS = ("課税所得入力・研究", "研究探索明細", "給与年収・研究", "住宅併用・研究")
RESEARCH_FORMULA_ANCHORS = {
    "課税所得入力・研究": ("B29", "B31", "B55"),
    "研究探索明細": ("A2", "B2", "C2"),
    "給与年収・研究": ("B13", "B19", "B67"),
    "住宅併用・研究": ("B27", "B43", "B46"),
}
MARKER = "統合検証専用・正式配布HOLD"
BASE_TITLE = "ふるさと納税 寄附限度額試算    v4.18.36"
MAX_REVIEW_VBA_BYTES = 25 * 1024 * 1024

def add_research_review(book):
    from research_direct_input_screen import add_sheets as direct
    from research_salary_source_free import add_sheets as salary
    if any(name in book.sheetnames for name in RESEARCH_SHEETS):
        raise ValueError("INTEGRATION_RESEARCH_SHEET_COLLISION")
    if book.active.title != "操作画面" or book.active["A1"].value != BASE_TITLE:
        raise ValueError("INTEGRATION_BASE_TITLE_MISMATCH")
    direct(book)
    salary(book)
    # Keep the production home active and all old formulas/layout untouched.
    # Formula sheets are visible only in the explicitly non-release review.
    book["操作画面"]["A1"] = BASE_TITLE + " " + MARKER
    if book.active.title != "操作画面":
        raise ValueError("INTEGRATION_ACTIVE_SHEET_CHANGED")
    return book

def _publish_closed_files(staged):
    created = []
    try:
        for source, target in staged:
            os.link(source, target)
            created.append((source, target))
    except BaseException:
        for source, target in reversed(created):
            try:
                # Never remove an unrelated file placed in the directory.
                if os.path.samestat(source.stat(), target.lstat()):
                    target.unlink()
            except FileNotFoundError:
                pass
        raise


def stage(folder):
    from build_workbook import build
    folder = Path(folder)
    if folder.exists() or folder.is_symlink():
        raise FileExistsError("INTEGRATION_STAGE_ALREADY_EXISTS")
    folder.parent.mkdir(parents=True, exist_ok=True)
    # Build and copy everything on the same volume before reserving the
    # destination. A missing dependency or an incomplete build is not a kit.
    with TemporaryDirectory(prefix=".integrated-stage-", dir=folder.parent) as temporary:
        scratch = Path(temporary)
        build(ROOT / "workbook/baseline.xlsx", scratch / "Furusato_nouzei.xlsx",
              integration_review=True)
        for source in ("tools/setup.ps1", "vba/TaxLawUpdater.bas"):
            shutil.copyfile(ROOT / source, scratch / Path(source).name)
        (scratch / "README.txt").write_text(
            "統合検証専用・正式配布HOLD\n"
            "架空入力・PC1実機試験専用。顧客データを入力しない。\n"
            "PDF読取EXE未同梱。既存の通常版から独立した検証用生成物。\n"
            "研究結果は通常版の限度額・案件保存・PDF出力に未連携。\n"
            "正式な納品・公開に使用してはならない。\n", encoding="utf-8")
        names = ("Furusato_nouzei.xlsx", "setup.ps1", "TaxLawUpdater.bas", "README.txt")
        if any(not (scratch / name).is_file() or (scratch / name).stat().st_size == 0
               for name in names):
            raise ValueError("INTEGRATION_STAGE_INCOMPLETE")
        folder.mkdir(exist_ok=False)
        _publish_closed_files((scratch / name, folder / name) for name in names)
    print("INTEGRATION_REVIEW_STAGE_ONLY_NO_READER_NO_RELEASE")


def _unique_fixture_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError("INTEGRATION_FIXTURE_DUPLICATE_FIELD")
        fields[key] = value
    return fields


def _reject_nonfinite_fixture(_):
    raise ValueError("INTEGRATION_FIXTURE_NONFINITE_NUMBER")


def _case_identity(value):
    """Compare numeric inputs by value, not by integer versus float spelling."""
    if type(value) in (int, float):
        if type(value) is float and not isfinite(value):
            raise ValueError("INTEGRATION_FIXTURE_NONFINITE_NUMBER")
        return ("number", value)
    if type(value) is dict:
        return ("object", tuple((key, _case_identity(item)) for key, item in sorted(value.items())))
    if type(value) is list:
        return ("array", tuple(map(_case_identity, value)))
    # Python compares bool to int, but they are distinct JSON inputs.
    return (type(value).__name__, value)


# The Windows reader iterates the keys it receives for these groups, so an
# incomplete object otherwise removes the corresponding Excel comparisons.
HOUSING_EXPECTED_FIELDS = frozenset(
    {f"{column}{row}" for column in ("B","C") for row in range(13,21)}
    | {f"B{row}" for row in (*range(23,28), *range(54,58))}
)
COMPARISON_EXPECTED_FIELDS = frozenset({"B43","B44","B45","B46"})
COMPARISON_MESSAGES = frozenset({"ワンストップが低額","確定申告が低額","同額"})


INCOME_FIELDS_FOR_HOUSING = frozenset({"B4","B5","B6","B7","B53","B63"})
HOUSING_BASE_FIELDS = frozenset({"B4","B5","B6","B7"})
HOUSING_COMPARISON_FIELDS = HOUSING_BASE_FIELDS | {"B38","B39","B40","B41"}


def _is_finite_number(value):
    # PowerShell writes these as [double]. Neither booleans, numeric-looking
    # strings, nor values outside finite double range are fixture numbers.
    if type(value) not in (int, float):
        return False
    try:
        if not isfinite(value):
            return False
        # The native checker writes and compares [double] values. Never
        # admit an integer whose exact JSON value changes at that boundary:
        # it can collapse distinct inputs or mask a one-yen mismatch.
        return type(value) is float or float(value) == value
    except OverflowError:
        return False


def _check_housing_input_contract(group, row):
    if group not in ("housingCases", "comparisonCases"):
        return
    housing = HOUSING_BASE_FIELDS if group == "housingCases" else HOUSING_COMPARISON_FIELDS
    if set(row["cells"]) != INCOME_FIELDS_FOR_HOUSING or set(row["housing"]) != housing:
        # Existing Windows readers write only the provided properties.
        # Exact input coverage prevents values leaking from the previous case.

        raise ValueError("INTEGRATION_FIXTURE_INCOMPLETE_HOUSING_INPUT")
    income, inputs = row["cells"], row["housing"]
    numeric_income = INCOME_FIELDS_FOR_HOUSING - {"B7"}
    numeric_housing = {"B4", "B5"} | ({"B38"} if group == "comparisonCases" else set())
    if (any(not _is_finite_number(income[key]) for key in numeric_income)
            or any(not _is_finite_number(inputs[key]) for key in numeric_housing)
            or type(income["B7"]) is not str or not income["B7"].strip()
            or any(type(inputs[key]) is not str or not inputs[key].strip()
                   for key in housing - numeric_housing)):
        raise ValueError("INTEGRATION_FIXTURE_INVALID_HOUSING_INPUT_TYPE")


def _check_output_contract(group, row):
    if group not in ("housingCases", "comparisonCases"):
        return
    if "expected" not in row:
        raise ValueError("INTEGRATION_FIXTURE_MISSING_EXPECTED_RESULTS")
    expected = row["expected"]
    if group == "comparisonCases" and expected is None:
        return  # Explicitly gated comparison must show blank results.
    keys = HOUSING_EXPECTED_FIELDS if group == "housingCases" else COMPARISON_EXPECTED_FIELDS
    if type(expected) is not dict or set(expected) != keys:
        raise ValueError("INTEGRATION_FIXTURE_INCOMPLETE_EXPECTED_RESULTS")
    if group == "comparisonCases" and (
            type(expected["B46"]) is not str or expected["B46"] not in COMPARISON_MESSAGES
            or any(not _is_finite_number(expected[k]) for k in ("B43","B44","B45"))):
        raise ValueError("INTEGRATION_FIXTURE_INVALID_EXPECTED_RESULTS")
    if group == "housingCases" and any(
            value is not None and not _is_finite_number(value) for value in expected.values()):
        raise ValueError("INTEGRATION_FIXTURE_INVALID_EXPECTED_RESULTS")


DIRECT_INPUT_FIELDS = frozenset("B4 B5 B9 B10 C9 C10 B14 B15 B16 B17 B19 B26 B27".split())
DIRECT_EXPECTED_FIELDS = frozenset("B29 B30 B31 B48 B49".split())
DIRECT_GRID_FIELDS = frozenset("B52 B53 B54 B55 B57".split())


def _check_direct_case_contract(row):
    # The real Excel reader addresses these keys explicitly; an absent key
    # otherwise looks like blank input or zero expected output.
    for key, fields in (("cells", DIRECT_INPUT_FIELDS), ("expected", DIRECT_EXPECTED_FIELDS),
                        ("grid", DIRECT_GRID_FIELDS), ("ordinaryGrid", DIRECT_GRID_FIELDS)):
        values = row.get(key)
        if type(values) is not dict or set(values) != fields:
            raise ValueError("INTEGRATION_FIXTURE_INCOMPLETE_DIRECT_CASE")
    cells = row["cells"]
    text_fields = {"B5", "B17", "B26"}
    if (any(type(cells[key]) is not str or not cells[key].strip() for key in text_fields)
            or any(not _is_finite_number(cells[key]) for key in DIRECT_INPUT_FIELDS - text_fields - {"C9", "C10"})
            or any(cells[key] is not None and not _is_finite_number(cells[key]) for key in ("C9", "C10"))
            or any(not _is_finite_number(value) for value in row["expected"].values())):
        raise ValueError("INTEGRATION_FIXTURE_INVALID_DIRECT_CASE")
    for group, label in (("grid", "総合＋一般長期"), ("ordinaryGrid", "総合課税内のみ")):
        grid = row[group]
        if grid["B52"] != label or any(
                grid[key] is not None and not _is_finite_number(grid[key])
                for key in DIRECT_GRID_FIELDS - {"B52"}):
            raise ValueError("INTEGRATION_FIXTURE_INVALID_DIRECT_CASE")


SALARY_INPUT_FIELDS = frozenset(
    "B4 B5 B6 B7 B8 D4 D5 D6 D7 D8 D9 D13 D14 D15 D16 D17 D18 D19 D20 D22 D23 B51 B52 B53 B54".split()
)
SALARY_TEXT_FIELDS = frozenset("B7 B8 D4 D20 B51 B54".split())
SALARY_EXPECTED_FIELDS = frozenset("B13 B14 B15 B16 B17 B18 B19".split())
RETURN_EXPECTED_FIELDS = frozenset("B56 B65 B66 B67".split())


def _check_salary_case_contract(group, row):
    # The native Excel checker accesses named addresses; absent JSON fields
    # otherwise become null and can be coerced to an apparent zero value.
    if group not in ("cases", "returnCases"):
        return
    keys = SALARY_EXPECTED_FIELDS if group == "cases" else RETURN_EXPECTED_FIELDS
    expected = row.get("expected")
    if (type(expected) is not dict or set(expected) != keys
            or any(not _is_finite_number(value) for value in expected.values())):
        raise ValueError("INTEGRATION_FIXTURE_INVALID_SALARY_RETURN_EXPECTED")
    if group == "cases":
        cells = row.get("cells")
        if type(cells) is not dict or set(cells) != SALARY_INPUT_FIELDS:
            raise ValueError("INTEGRATION_FIXTURE_INCOMPLETE_SALARY_INPUT")
        if (any(type(cells[key]) is not str or not cells[key].strip() for key in SALARY_TEXT_FIELDS)
                or any(not _is_finite_number(cells[key]) for key in SALARY_INPUT_FIELDS - SALARY_TEXT_FIELDS)):
            raise ValueError("INTEGRATION_FIXTURE_INVALID_SALARY_INPUT")


def _check_distinct_case_inputs(group, rows):
    if group == "returnCases":
        keys = ("year", "municipality", "donation")
    elif group in ("housingCases", "comparisonCases"):
        keys = ("cells", "housing")
    else:
        keys = ("cells",)
    seen = set()
    for row in rows:
        if any(key not in row for key in keys):
            raise ValueError("INTEGRATION_FIXTURE_MISSING_CASE_INPUT")
        if group == "returnCases":
            if (type(row["year"]) is not int or type(row["donation"]) is not int
                    or not _is_finite_number(row["year"])
                    or not _is_finite_number(row["donation"])
                    or row["municipality"] not in ("standard", "designated")):
                raise ValueError("INTEGRATION_FIXTURE_INVALID_CASE_INPUT")
        elif any(not isinstance(row[key], dict) or not row[key] for key in keys):
            raise ValueError("INTEGRATION_FIXTURE_INVALID_CASE_INPUT")
        _check_housing_input_contract(group, row)
        _check_output_contract(group, row)
        # Expected values do not count as a distinct scenario. Key order is immaterial.
        identity = tuple(_case_identity(row[key]) for key in keys)
        if identity in seen:
            raise ValueError("INTEGRATION_FIXTURE_DUPLICATE_CASE_INPUT")
        seen.add(identity)


def bind_fixtures(folder, workbook):
    """Bind same-run synthetic oracle fixtures to the exact staged XLSM bytes."""
    folder, workbook = Path(folder), Path(workbook)
    source_head = os.environ.get("GITHUB_SHA", "")
    run_id = os.environ.get("GITHUB_RUN_ID", "")
    attempt = os.environ.get("GITHUB_RUN_ATTEMPT", "")
    if not re.fullmatch(r"[0-9a-f]{40}", source_head):
        raise ValueError("INTEGRATION_SOURCE_SHA_REQUIRED")
    if not re.fullmatch(r"[1-9][0-9]*", run_id):
        raise ValueError("INTEGRATION_RUN_ID_REQUIRED")
    if not re.fullmatch(r"[1-9][0-9]*", attempt):
        raise ValueError("INTEGRATION_RUN_ATTEMPT_REQUIRED")
    if workbook.name != "Furusato_nouzei.xlsm" or not workbook.is_file():
        raise ValueError("INTEGRATION_EXPECTED_XLSM_REQUIRED")
    # Scope validation and the recorded digest must describe the same snapshot.
    staged_bytes = workbook.read_bytes()
    with ZipFile(BytesIO(staged_bytes)) as z:
        entries = z.infolist()
        projects = [entry for entry in entries if entry.filename == "xl/vbaProject.bin"]
        if not projects:
            raise ValueError("INTEGRATION_VBA_PROJECT_MISSING")
        if len(projects) != 1 or projects[0].is_dir() or projects[0].file_size <= 0:
            raise ValueError("INTEGRATION_VBA_PROJECT_AMBIGUOUS_OR_EMPTY")
        # A hash identifies the bytes, not which duplicate member a reader
        # selects. Do not bind fixture expectations to an ambiguous package.
        if len({entry.filename for entry in entries}) != len(entries):
            raise ValueError("INTEGRATION_DUPLICATE_PACKAGE_MEMBER")
        project = projects[0]
        if project.file_size > MAX_REVIEW_VBA_BYTES:
            raise ValueError("INTEGRATION_VBA_PROJECT_TOO_LARGE")
        # openpyxl does not read VBA in this mode. Read the entry to EOF
        # for ZIP CRC/size integrity only; never parse or run VBA.
        try:
            size = 0
            with z.open(project) as module:
                while chunk := module.read(64 * 1024):
                    size += len(chunk)
        except (BadZipFile, EOFError, decompression_error) as exc:
            raise ValueError("INTEGRATION_VBA_PROJECT_DAMAGED") from exc
        if size != project.file_size:
            raise ValueError("INTEGRATION_VBA_PROJECT_DAMAGED")
    with BytesIO(staged_bytes) as file:
        book = load_workbook(file, read_only=True, keep_links=True)
        try:
            # The isolated research workbook has no external workbook links.
            # Keep link metadata visible during inspection; never resolve links.
            if book._external_links:
                raise ValueError("INTEGRATION_EXTERNAL_WORKBOOK_LINKS")
            # The marker on its own is not the title emitted by the review build.
            if (book.active is None or book.active.title != "操作画面"
                    or book["操作画面"]["A1"].value != BASE_TITLE + " " + MARKER
                    or not set(RESEARCH_SHEETS).issubset(book.sheetnames)):
                raise ValueError("INTEGRATION_WRONG_WORKBOOK_SCOPE")
            for name in RESEARCH_SHEETS:
                expected_state = "hidden" if name == "研究探索明細" else "visible"
                if book[name].sheet_state != expected_state:
                    raise ValueError("INTEGRATION_RESEARCH_SHEET_VISIBILITY")
                # Non-release kit metadata alone is insufficient after a
                # sheet has been replaced with values or an empty template.
                if any(book[name][address].data_type != "f"
                       for address in RESEARCH_FORMULA_ANCHORS[name]):
                    raise ValueError("INTEGRATION_RESEARCH_FORMULA_REQUIRED")
        finally:
            book.close()
    digest = hashlib.sha256(staged_bytes).hexdigest()
    outputs = []
    for name, schema, groups in (
        ("expected.json", "direct-taxable-excel-research/v1", {"cases": 30}),
        ("salary-expected.json", "source-free-salary-research/v1",
         {"cases": 52, "returnCases": 12, "housingCases": 24, "comparisonCases": 48}),
    ):
        obj = json.loads((folder / name).read_text(encoding="utf-8"),
                         object_pairs_hook=_unique_fixture_fields,
                         parse_constant=_reject_nonfinite_fixture)
        if (not isinstance(obj, dict) or obj.get("schema") != schema or obj.get("sourceSha") != source_head
                or obj.get("runId") != run_id
                or obj.get("runAttempt") != attempt
                or obj.get("syntheticOnly") is not True or obj.get("release") != "HOLD"
                or any(not isinstance(obj.get(group), list)
                       or len(obj[group]) != count
                       or any(not isinstance(case, dict) for case in obj[group])
                       for group, count in groups.items())):
            raise ValueError("INTEGRATION_FIXTURE_PROVENANCE_MISMATCH")
        for group in groups:
            if schema == "direct-taxable-excel-research/v1":
                for case in obj[group]:
                    _check_direct_case_contract(case)
            else:
                for case in obj[group]:
                    _check_salary_case_contract(group, case)
            _check_distinct_case_inputs(group, obj[group])
        original = folder / ("research.xlsx" if name == "expected.json" else "salary.xlsx")
        if hashlib.sha256(original.read_bytes()).hexdigest() != obj.get("bookSha256"):
            raise ValueError("INTEGRATION_STANDALONE_FIXTURE_HASH_MISMATCH")
        obj["integratedReview"] = True
        obj["standaloneBookSha256"] = obj["bookSha256"]
        obj["bookSha256"] = digest
        outputs.append((folder / ("integrated-" + name), obj))
    if any(path.exists() for path, _ in outputs):
        raise FileExistsError("INTEGRATION_FIXTURE_OUTPUT_ALREADY_EXISTS")
    # Both JSON files must serialize and flush before either can be published.
    # Keep temporary files on this volume and publish without overwriting.
    # The existing caller consumes the pair only after the command succeeds.
    with TemporaryDirectory(prefix=".integrated-binding-", dir=folder) as temporary:
        staged = []
        for target, obj in outputs:
            path = Path(temporary) / target.name
            with path.open("x", encoding="utf-8") as out:
                json.dump(obj, out, ensure_ascii=False)
                out.flush()
                os.fsync(out.fileno())
            staged.append((path, target))
        _publish_closed_files(staged)
    print("INTEGRATED_SYNTHETIC_ORACLES_BOUND_TO_STAGED_XLSM_NOT_RELEASE")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("stage")
    prep.add_argument("folder", type=Path)
    bind = sub.add_parser("bind")
    bind.add_argument("folder", type=Path)
    bind.add_argument("workbook", type=Path)
    args = parser.parse_args()
    if args.command == "stage":
        stage(args.folder)
    else:
        bind_fixtures(args.folder, args.workbook)
