"""Local-only edits for one taxpayer per row; no full PDF is retained.

The source withholding total is intentionally *not* an editable input.
An edited source is ALWAYS a provisional assumption, never a tax decision.
All rows are validated before any output is written (atomic create; never overwrite an existing result).
"""
from __future__ import annotations
import csv
import io
import os
import stat
import re
from pathlib import Path

from audit_salary_donation_limit import BASIC, independent_nta_fifth_table_salary_income
from audit_withholding_reconciliation import reconcile, progressive_income_tax
from bulk_salary_only import (
    COLUMNS, REPORT_COLUMNS, EDIT_COLUMNS, EDIT_FIELDS, _life_deductions,
    write_batch_bridge, pack_editor_source, editor_warning_codes,
    G08_GUARD_PREFIX, G08_OLD_PREFIX, G08_GUARD_REIMPORT, retain_original_g08_guard,
    G29_RECONCILE,
    NATIVE_REVIEW_REASONS, native_hold_reason,
    year_order_diagnostic_warnings_clear, SOURCE_DEDUCTION_HOLDS, SOURCE_GUARD_PREFIX, SOURCE_GUARD_SENTINEL,
    EDITOR_ACCEPTED_SOURCE, EDITOR_DISPLAY_SOURCE,
)
from automatic_slip_reference import make_automatic_reference
from batch_source_deductions import (
    reconcile_mortgage_deductions, reviewed_family_details,
    reviewed_positive_salary_adjustment,
    MortgageDeductionError,
)
from recipient_name import decode as decode_name

INPUT_COLUMNS = ("PAGE", "RECIPIENT_NAME_HEX") + EDIT_COLUMNS
VALID_SOURCE = EDITOR_ACCEPTED_SOURCE
VALID_MUNI = ("STANDARD", "DESIGNATED", "SPECIAL", "UNCERTAIN")
CODE = re.compile(r"[A-Z0-9_]+")
LIMIT_BYTES = 300_000


def fail(code):
    raise ValueError(code)


def parse_integer(value, *, optional=False):
    if optional and value == "":
        return None
    if not isinstance(value, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,11})", value):
        fail("EDIT_NUMERIC_INVALID")
    number = int(value)
    if number > 10**12:
        fail("EDIT_NUMERIC_OVERSIZED")
    return number


def _source_deduction_guard(warnings):
    """Separate immutable-at-import provenance tags from reader warnings.

    A TSV itself is not an authenticated source; the workbook also retains
    the original tag text in a protected, non-editable overview shadow.
    """
    def guard_code(code):
        return code.startswith(SOURCE_GUARD_PREFIX) or code == SOURCE_GUARD_SENTINEL
    tags = [code for code in warnings if guard_code(code)]
    actual = [code for code in warnings if not guard_code(code)]
    if not tags:
        return actual, tags, None
    pattern = r"(?:0|[1-9][0-9]{0,12}|MISSING|INVALID)"
    if (len(tags) != 6 or tags[0] != SOURCE_GUARD_SENTINEL or
            tags[1] != SOURCE_GUARD_PREFIX + "V1" or
            tags[2] not in (SOURCE_GUARD_PREFIX + "YEAR_2025", SOURCE_GUARD_PREFIX + "YEAR_2026") or
            not re.fullmatch(SOURCE_GUARD_PREFIX + "G06_" + pattern, tags[3]) or
            not re.fullmatch(SOURCE_GUARD_PREFIX + "G27_" + pattern, tags[4]) or
            not tags[5].startswith(SOURCE_GUARD_PREFIX + "REASON_") or
            tags[5][len(SOURCE_GUARD_PREFIX + "REASON_"):] not in SOURCE_DEDUCTION_HOLDS):
        return actual + ["INVALID_EDITOR_SOURCE_METADATA"], [], {"invalid": True}
    def read(tag, key):
        raw = tag[len(SOURCE_GUARD_PREFIX + key + "_"):]
        if raw in ("MISSING", "INVALID"):
            return raw
        value = int(raw)
        return value if value <= 10**12 else "INVALID"
    return actual, tags, {
        "year": int(tags[2][-4:]),
        "G06": read(tags[3], "G06"), "G27": read(tags[4], "G27"),
        "reason": tags[5][len(SOURCE_GUARD_PREFIX + "REASON_"):],
    }


def source_deduction_hold(record):
    """Never hide an original printed mismatch in a no-edit calculation.

    Compare SOURCE-year statutory totals, not the target projections.
    A genuine correction matching the preserved printed figures can enter
    the existing explicitly provisional scenario; this is not source approval.
    """
    guard = record.get("source_deduction_guard")
    if guard is None:
        return None
    if guard.get("invalid") or guard.get("year") != record["year"]:
        return "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW"
    f = record["fields"]
    life, printed_life = f.get("life_deduction_reference"), guard["G27"]
    if (printed_life == "INVALID" or
            (type(printed_life) is int and life != printed_life) or
            (printed_life == "MISSING" and guard["reason"] == "MORTGAGE_LIFE_PREMIUM_REVIEW")):
        return "MORTGAGE_LIFE_PREMIUM_REVIEW"
    printed_total = guard["G06"]
    if type(printed_total) is not int or f.get("deductions_reference") != printed_total:
        return "MORTGAGE_DEDUCTION_DETAIL_REVIEW"
    return None


def evidence_from_edit(row):
    year = parse_integer(row["EDIT_SOURCE_YEAR"], optional=True)
    target = parse_integer(row["EDIT_TARGET_YEAR"], optional=True)
    if year not in (2025, 2026) or target not in (2025, 2026):
        fail("EDIT_YEAR_INVALID")
    values = {
        k: parse_integer(row["EDIT_" + k.upper()], optional=True)
        for k in EDIT_FIELDS
    }
    values = {k: v for k, v in values.items() if v is not None}
    trial_donation = values.pop("trial_donation", None)
    if trial_donation is not None and (trial_donation < 2000 or trial_donation % 1000):
        fail("EDIT_TRIAL_DONATION_INVALID")
    if row["EDIT_FORMAT"] not in VALID_SOURCE or row["EDIT_MUNI_CLASS"] not in VALID_MUNI:
        fail("EDIT_SOURCE_OR_MUNICIPALITY_INVALID")
    warning_str = row["EDIT_WARNINGS"]
    if type(warning_str) is not str or len(warning_str) > 250:
        fail("EDIT_WARNINGS_INVALID")
    warnings = warning_str.split("|") if warning_str else []
    if any(len(code) > 64 or not CODE.fullmatch(code) for code in warnings):
        fail("EDIT_WARNINGS_INVALID")
    warnings, source_tags, source_guard = _source_deduction_guard(warnings)

    # G08 is captured at import, not inferred by the scenario. Unknown,
    # malformed or duplicate reserved tags require the original re-import.
    g29_tags=[w for w in warnings if w.startswith(G29_RECONCILE)]
    original_g29=(g29_tags[0] if len(g29_tags)==1 and
                  g29_tags[0] in (G29_RECONCILE+"2025",G29_RECONCILE+"2026") else None)
    if original_g29:
        warnings = [w for w in warnings if w != original_g29]
    original_g08_tags = [w for w in warnings if w.startswith((G08_GUARD_PREFIX, G08_OLD_PREFIX))]
    warnings = [w for w in warnings if not w.startswith((G08_GUARD_PREFIX, G08_OLD_PREFIX))]
    original_g08_guard = None
    if original_g08_tags:
        if (len(original_g08_tags) == 1 and re.fullmatch(
                G08_GUARD_PREFIX + r"V2_(?:2025|2026)_(?:0|[1-9][0-9]{0,11})_(?:0|[1-9][0-9]{0,11})_(?:MISSING|0|[1-9][0-9]{0,11})",
                original_g08_tags[0])):
            original_g08_guard = original_g08_tags[0]
        else:
            original_g08_guard = G08_GUARD_REIMPORT

    record = {"year": year, "fields": values, "filing_trial_donation": trial_donation,
              "original_g08_guard": original_g08_guard,
              "original_g29": original_g29,
              "format": row["EDIT_FORMAT"], "warnings": warnings,
              "source_guard_tags": source_tags,
              "source_deduction_guard": source_guard,
              "municipality_hint": {"class": row["EDIT_MUNI_CLASS"]}}
    return record, target


def reconstruct_total(record, target):
    """Statutory deduction recomputation without accepting the printed total."""
    fields = record["fields"]
    source_year = record["year"]
    needed = ("salary_gross", "salary_reference",
              "income_tax_withheld", "social_insurance")
    if not all(type(fields.get(k)) is int for k in needed):
        fail("EDIT_REQUIRED_FIELDS_MISSING")
    gross = fields["salary_gross"]
    salary_income = fields["salary_reference"]
    adjust = fields.get("income_adjustment", 0)
    if gross > 20_000_000 or salary_income > gross:
        fail("EDIT_SALARY_OUTSIDE_SUPPORTED_SCOPE")
    if type(adjust) is not int or not 0 <= adjust <= 150_000:
        fail("EDIT_INCOME_ADJUSTMENT_INVALID")
    if salary_income != independent_nta_fifth_table_salary_income(
            source_year, gross) - adjust:
        fail("EDIT_SALARY_INCOME_MISMATCH")
    if adjust:
        try:
            reviewed_positive_salary_adjustment(fields, source_year, target)
        except (MortgageDeductionError, ValueError, TypeError, KeyError):
            fail("EDIT_INCOME_ADJUSTMENT_REVIEW")
    basic = next((amount for maximum, amount in BASIC[source_year]
                  if salary_income <= maximum), None)
    if basic is None:
        fail("EDIT_BASIC_DEDUCTION_OUTSIDE_SCOPE")
    try:
        family = reviewed_family_details(fields, source_year, target)
    except MortgageDeductionError:
        fail("EDIT_FAMILY_DEDUCTION_REVIEW")
    eligible = source_year == 2026 and family["has_eligible_under23"]
    try:
        life, _ = _life_deductions(fields, year=source_year,
                                   eligible_under23=eligible)
    except ValueError:
        fail("EDIT_LIFE_PREMIUM_INVALID")
    quake = fields.get("earthquake_deduction_reference", 0)
    if (type(quake) is not int or quake > 50_000 or
            fields.get("old_long_premium_reference", 0) != 0):
        fail("EDIT_EARTHQUAKE_PREMIUM_REVIEW")
    spouse = fields.get("spouse_deduction_reference", 0)
    if type(spouse) is not int or spouse not in (0, 380_000):
        fail("EDIT_SPOUSE_DEDUCTION_REVIEW")
    if spouse and (type(fields.get("spouse_income_reference")) is not int or
                   fields["spouse_income_reference"] >
                   (580_000 if source_year == 2025 else 620_000)):
        fail("EDIT_SPOUSE_DEDUCTION_REVIEW")
    if any(fields.get(k, 0) for k in
           ("special_relative_count", "special_relative_deduction_reference")):
        fail("EDIT_SPECIAL_RELATIVE_REVIEW")
    total = (fields["social_insurance"] + basic + life + quake + spouse
             + family["national"])
    fields.update({"basic_reference": basic,
                   "life_deduction_reference": life,
                   "deductions_reference": total})
    # Source-year national total is rebuilt, then target-year national total
    # is reprojected by the independent approved deduction model. The main
    # overview must NOT display stale G06 from the preceding-year slip.
    target_salary = independent_nta_fifth_table_salary_income(target, gross) - adjust
    try:
        return reconcile_mortgage_deductions(
            fields, source_year, target, basic, salary_income,
            target_salary)["target_national"]
    except MortgageDeductionError as exc:
        if str(exc) == "MORTGAGE_SPOUSE_DEDUCTION_REVIEW":
            fail("EDIT_SPOUSE_DEDUCTION_REVIEW")
        fail("EDIT_DEDUCTIONS_NOT_RECONCILED")
    except (TypeError, ValueError):
        fail("EDIT_DEDUCTIONS_NOT_RECONCILED")


class _FatalEditorSourceWarning(ValueError):
    """Stops a scenario before tax calculation; never an admission decision."""


def _source_warning_display(record):
    # TSV uppercases source field identifiers. Restore *only* existing reader
    # enum spellings for its diagnostic classifier; unknown codes stay unknown.
    names = {code.upper(): code for code in NATIVE_REVIEW_REASONS}
    if len(names) != len(NATIVE_REVIEW_REASONS):
        return "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW"
    reason = native_hold_reason({"format": record["format"], "warnings":
                                [names.get(w, w) for w in record["warnings"]]})
    return (reason if reason != "AUTO_SOURCE_HOLD"
            else "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")


def scenario_for_edit(record):
    """Explicit editor calculation, not evidence of an original slip match.

    Preserve entered/source G08 and G29 in the editor/overview. Only this
    detached calculation copy receives the modeled year-end tax and housing
    allocation. The import entry point never calls this helper.
    """
    fields = dict(record["fields"])
    warnings = record["warnings"]
    if any(w.startswith(("INVALID_", "CONFLICT_", "AMBIGUOUS_",
                         "UNSUPPORTED_", "UNVERIFIED_", "OCR_REQUIRES_VERIFICATION",
                         "YEAR_NOT_APPROVED")) for w in warnings):
        raise _FatalEditorSourceWarning("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")

    original_guard = record.get("original_g08_guard")
    if original_guard is not None:
        captured = re.fullmatch(G08_GUARD_PREFIX + r"V2_(2025|2026)_(0|[1-9][0-9]{0,11})_(0|[1-9][0-9]{0,11})_(MISSING|0|[1-9][0-9]{0,11})", original_guard)
        if (captured is None or int(captured[1]) != record["year"] or
                fields.get("income_tax_withheld") != int(captured[2]) or
                fields.get("deductions_reference") != int(captured[3]) or
                fields.get("life_deduction_reference") != (0 if captured[4] == "MISSING" else int(captured[4])) or
                any(fields.get(k) not in (None, 0) for k in
                    ("mortgage_credit", "mortgage_possible_credit",
                     "mortgage_occupancy_year", "mortgage_claim_count")) or
                reconcile(record["year"], fields).get("source_tax") != "MATCH"):
            fail("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")

    taxable = max(0, fields["salary_reference"] -
                  fields["deductions_reference"]) // 1000 * 1000
    tax = progressive_income_tax(taxable)
    entered = fields["income_tax_withheld"]
    if not 0 <= entered <= fields["salary_gross"]:
        fail("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
    applied = fields.get("mortgage_credit", 0)
    housing = any(fields.get(k) not in (None, 0) for k in (
        "mortgage_credit", "mortgage_possible_credit",
        "mortgage_occupancy_year", "mortgage_claim_count"))
    # A missing printed/applied G29 is not an entered zero. In the
    # native PDF route, a blank housing field (or retained missing-credit
    # warning) must remain review-only until an actual numeric correction
    # or a fresh original read is available. Inferred zero explicitly
    # established by the reader and normal non-housing blanks stay valid.
    if (record["format"] in ("PDF_TEXT", "PDF_PAGE_SELECTED")
            and "mortgage_credit" not in fields
            and (housing or "MORTGAGE_APPLIED_CREDIT_MISSING" in warnings)):
        fail("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
    if record.get("original_g29") and (
            record["original_g29"] != G29_RECONCILE+str(record["year"]) or
            record["format"] not in ("PDF_TEXT","PDF_PAGE_SELECTED") or not housing or
            type(fields.get("mortgage_credit")) is not int or
            type(fields.get("mortgage_possible_credit")) is not int):
        fail("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
    if housing:
        possible = fields.get("mortgage_possible_credit")
        # A blank allowable amount can mean the applied credit was fully
        # used. A positive entered source tax is required to make this
        # explicit provisional assumption; otherwise ask for the amount.
        if possible is None:
            if fields.get("mortgage_occupancy_year") == record["year"]:
                fail("EDIT_MORTGAGE_POSSIBLE_REQUIRED")
            if not (entered > 0 and applied > 0):
                fail("EDIT_MORTGAGE_POSSIBLE_REQUIRED")
            possible = applied
        if not 0 < possible <= 100_000_000 or not 0 <= applied <= possible:
            fail("EDIT_MORTGAGE_POSSIBLE_REQUIRED")
        if record.get("original_g29") and applied != min(tax, possible):
            fail("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
        applied = min(tax, possible)
        fields.update(mortgage_credit=applied, mortgage_possible_credit=possible)
    fields["income_tax_withheld"] = ((tax-applied)*1021//100_000)*100
    scenario = {**record, "fields": fields, "manual_edit_scenario": True}
    if reconcile(record["year"], fields).get("source_tax") != "MATCH":
        fail("EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
    return scenario


def evaluated_row(page, name_hex, record, target, total, reason="EDIT_INPUT_REVIEW_REQUIRED"):
    if record is None or target not in (2025, 2026):
        return {
            **{k: (page if k == "PAGE" else
                   "HOLD" if k == "STATUS" else
                   "EDIT_INPUT_REVIEW_REQUIRED" if k == "REASON" else "")
               for k in COLUMNS},
            **{k: "" for k in REPORT_COLUMNS},
            "RECIPIENT_NAME_HEX": name_hex,
            "FILING_LIMIT": "", "FILING_TRIAL_DONATION": "", "FILING_TRIAL_BURDEN": "",
            **{k: "" for k in EDIT_COLUMNS},
        }
    fields = record["fields"]
    row = {
        "PAGE": page, "YEAR": target,
        "SALARY_GROSS": fields.get("salary_gross", ""),
        "SALARY_INCOME": fields.get("salary_reference", ""),
        "TOTAL_DEDUCTIONS": total if type(total) is int else "",
        "SOURCE_TAX": fields.get("income_tax_withheld", ""),
        "SOCIAL_INSURANCE": fields.get("social_insurance", ""),
        "REFERENCE_LIMIT": "", "STATUS": "HOLD",
        "REASON": reason,
        "RECIPIENT_NAME_HEX": name_hex, "FILING_LIMIT": "",
        "FILING_TRIAL_DONATION": "", "FILING_TRIAL_BURDEN": "",
        **{k: "" for k in REPORT_COLUMNS},
    }
    # If a known malformed G26 left only social insurance unreadable,
    # keep that source diagnostic through the missing-field gate as well.
    # Other missing required fields, invalid provenance or unrelated reasons
    # remain under the existing input/error policy. The same existing
    # classifier also recognizes unreadable or unverified G26 total/inner amounts.
    if (total is None and reason == "EDIT_REQUIRED_FIELDS_MISSING"
            and record["format"] in ("PDF_TEXT", "PDF_PAGE_SELECTED")
            and set(record["warnings"]) & {"INVALID_MULTIFORM_SOCIAL_INSURANCE",
                                           "UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED",
                                           "UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW",
                                           "UNSUPPORTED_G26_UNPARSED_AMOUNT"}
            and record.get("source_deduction_guard") is None
            and all(type(fields.get(k)) is int for k in
                    ("salary_gross", "salary_reference", "income_tax_withheld"))
            and "social_insurance" not in fields):
        row["REASON"] = _source_warning_display(record)
    # Preserve the analogous source-tax diagnostic when only G08 is absent.
    # A different missing required field or an earlier source deduction guard
    # must retain the preexisting error priority. This does not restore G08.
    if (total is None and reason == "EDIT_REQUIRED_FIELDS_MISSING"
            and record["format"] in ("PDF_TEXT", "PDF_PAGE_SELECTED")
            and set(record["warnings"]) & {"UNSUPPORTED_G08_UNPARSED_AMOUNT",
                                           "INVALID_MULTIFORM_INCOME_TAX_WITHHELD"}
            and record.get("source_deduction_guard") is None
            and all(type(fields.get(k)) is int for k in
                    ("salary_gross", "salary_reference", "social_insurance"))
            and "income_tax_withheld" not in fields):
        row["REASON"] = _source_warning_display(record)
    if total is not None:
        source_warning_reason = None
        try:
            scenario = scenario_for_edit(record)
            auto = make_automatic_reference(
                scenario, target, filing_trial_donation=record.get("filing_trial_donation"))
        except _FatalEditorSourceWarning:
            source_warning_reason = _source_warning_display(record)
            auto = {"status": "HOLD"}
        except (ValueError, TypeError, KeyError) as exc:
            auto = {"status": "HOLD", "reason": str(exc)}
        if auto["status"] == "AUTO_REFERENCE":
            row.update({
                "SALARY_INCOME": auto["salary_income"],
                "REFERENCE_LIMIT": "" if auto.get("first_year_filing_only") else auto["limit"],
                "STATUS": "PROVISIONAL",
                "REASON": ("EDIT_FIRST_YEAR_FILING_ONLY" if auto.get("first_year_filing_only")
                           else "EDIT_SCENARIO_HOUSING" if auto.get("mortgage_mode")
                           else "EDIT_SCENARIO"),
                "FILING_LIMIT": (auto.get("filing_limit")
                                 if auto.get("filing_limit") is not None else ""),
                "FILING_TRIAL_DONATION": (
                    auto.get("filing_trial_donation")
                    if auto.get("filing_trial_donation") is not None else ""),
                "FILING_TRIAL_BURDEN": (
                    auto.get("filing_trial_burden")
                    if auto.get("filing_trial_burden") is not None else ""),
            })
            row.update(auto["report_trace"])
        else:
            specific = {"EDIT_MORTGAGE_POSSIBLE_REQUIRED", "SALARY_ADJUSTMENT_FAMILY_REVIEW",
                        "MORTGAGE_OCCUPANCY_CLASS_REVIEW",
                        "MORTGAGE_LOCAL_TAX_REVIEW", "MORTGAGE_FIRST_YEAR_FILING_REVIEW"}
            if source_warning_reason is not None:
                row["REASON"] = source_warning_reason
            elif (auto.get("reason") == "SOURCE_TARGET_UNAPPROVED"
                    and type(record["year"]) is int and type(target) is int
                    and record["year"] == 2026 and target == 2025
                    and record.get("original_g08_guard") is None
                    and year_order_diagnostic_warnings_clear(
                        editor_warning_codes(record.get("warnings")))):
                row["REASON"] = "EDIT_SOURCE_YEAR_AFTER_TARGET"
            else:
                row["REASON"] = (auto.get("reason") if auto.get("reason") in specific
                                 else "EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW")
    row.update(pack_editor_source(record, target))
    row["EDIT_WARNINGS"] = retain_original_g08_guard(
        row["EDIT_WARNINGS"], record.get("original_g08_guard"))
    row["EDIT_WARNINGS"] = retain_original_g08_guard(
        row["EDIT_WARNINGS"], record.get("original_g29"))
    # Preserve the user's independent donation scenario across re-import.
    trial = record.get("filing_trial_donation")
    row["EDIT_TRIAL_DONATION"] = trial if trial is not None else ""
    return row


def _edit_records(handle):
    """The private edit wire format has exactly one physical line per record."""
    reader = csv.reader(handle, delimiter="\t", strict=True)
    try:
        header = next(reader, None)
        if header != list(INPUT_COLUMNS) or reader.line_num != 1:
            fail("EDIT_HEADER_INVALID")
        previous_line = reader.line_num
        for fields in reader:
            if reader.line_num != previous_line + 1 or len(fields) != len(INPUT_COLUMNS):
                fail("EDIT_ROW_COLUMNS_INVALID")
            previous_line = reader.line_num
            yield dict(zip(INPUT_COLUMNS, fields, strict=True))
    except csv.Error:
        raise ValueError("EDIT_TSV_SYNTAX_INVALID") from None


def _capture_edit_source(source: Path) -> bytes:
    """Bound a single ordinary-file read; never parse a changing path."""
    def fingerprint(st):
        return (st.st_dev, st.st_ino, st.st_mode, st.st_size,
                st.st_mtime_ns, st.st_ctime_ns)
    try:
        initial = source.lstat()
        if not stat.S_ISREG(initial.st_mode) or not 20 <= initial.st_size <= LIMIT_BYTES:
            fail("EDIT_FILES_INVALID")
        flags = os.O_RDONLY | getattr(os, "O_BINARY", 0)
        if os.name == "posix":
            flags |= os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0)
        descriptor = os.open(source, flags)
        try:
            before = os.fstat(descriptor)
            if (not stat.S_ISREG(before.st_mode) or
                    fingerprint(initial) != fingerprint(before)):
                fail("EDIT_FILES_INVALID")
            with os.fdopen(descriptor, "rb", closefd=False) as handle:
                raw = handle.read(LIMIT_BYTES + 1)
            after = os.fstat(descriptor)
            current = source.lstat()
            if (fingerprint(before) != fingerprint(after) or
                    fingerprint(after) != fingerprint(current) or
                    not 20 <= len(raw) == before.st_size <= LIMIT_BYTES):
                fail("EDIT_FILES_INVALID")
        finally:
            os.close(descriptor)
    except OSError:
        fail("EDIT_FILES_INVALID")
    return raw


def recalculate_file(source: Path, destination: Path):
    source, destination = Path(source), Path(destination)
    try:
        if (destination.exists() or destination.is_symlink() or
                source.resolve() == destination.resolve()):
            fail("EDIT_FILES_INVALID")
    except (OSError, RuntimeError):
        raise ValueError("EDIT_FILES_INVALID") from None
    raw = _capture_edit_source(source)
    with io.StringIO(raw.decode("ascii"), newline="") as handle:
        results = []
        for record in _edit_records(handle):
            if len(results) == 100:
                fail("EDIT_ROW_COLUMNS_INVALID")
            page = parse_integer(record["PAGE"])
            if page != len(results) + 1:
                fail("EDIT_PAGE_ORDER_INVALID")
            hex_name = record["RECIPIENT_NAME_HEX"]
            if len(hex_name) > 160:
                fail("EDIT_NAME_TOO_LONG")
            if hex_name:
                decode_name(hex_name)
            # Import can emit an unread page with no name and no editor data.
            # The edit wire does not retain its original reason. Preserve only
            # the row and a generic HOLD; never infer identity, year or amounts.
            # Nonempty or partial metadata still goes through full validation.
            if not hex_name and all(record[key] == "" for key in EDIT_COLUMNS):
                results.append(evaluated_row(page, "", None, None, None))
                continue
            try:
                evidence, target_year = evidence_from_edit(record)
            except ValueError as exc:
                # A known import-origin HOLD already has no calculation
                # authority. Keep this person and their sanitized inputs,
                # instead of stopping unrelated valid pages. The ordinary
                # malformed editor wire still fails closed as before.
                warning = record["EDIT_WARNINGS"]
                reason = str(exc)
                if ("INVALID_EDITOR_WARNING_METADATA" not in warning.split("|")
                        or reason not in ("EDIT_YEAR_INVALID", "EDIT_SOURCE_OR_MUNICIPALITY_INVALID")):
                    raise
                # Validate the entire editor wire before using the
                # import-origin exception. An early invalid year/format
                # must not mask an unrelated malformed cell or warning.
                if (len(warning) > 250 or any(
                        len(code) > 64 or not CODE.fullmatch(code)
                        for code in warning.split("|"))):
                    fail("EDIT_WARNINGS_INVALID")
                if (record["EDIT_FORMAT"] not in ("", *EDITOR_DISPLAY_SOURCE)
                        or record["EDIT_MUNI_CLASS"] not in VALID_MUNI):
                    fail("EDIT_SOURCE_OR_MUNICIPALITY_INVALID")
                source_year = parse_integer(record["EDIT_SOURCE_YEAR"], optional=True)
                target_year = parse_integer(record["EDIT_TARGET_YEAR"], optional=True)
                if target_year not in (2025, 2026):
                    fail("EDIT_YEAR_INVALID")
                safe = {k: parse_integer(record["EDIT_" + k.upper()], optional=True)
                        for k in EDIT_FIELDS}
                safe = {k: v for k, v in safe.items() if v is not None}
                trial = safe.pop("trial_donation", None)
                if trial is not None and (trial < 2000 or trial % 1000):
                    fail("EDIT_TRIAL_DONATION_INVALID")
                actual, tags, _ = _source_deduction_guard(warning.split("|"))
                retained = {"year": source_year, "fields": safe,
                            "format": record["EDIT_FORMAT"],
                            "warnings": actual, "source_guard_tags": tags,
                            "municipality_hint": {"class": record["EDIT_MUNI_CLASS"]}}
                row = evaluated_row(page, hex_name, None, None, None)
                row["REASON"] = reason
                row.update(pack_editor_source(retained, target_year))
                stamped=[w for w in warning.split("|") if w.startswith(G29_RECONCILE)]
                if stamped:
                    row["EDIT_WARNINGS"] = retain_original_g08_guard(
                        row["EDIT_WARNINGS"], stamped[0] if len(stamped)==1 and
                        stamped[0] in (G29_RECONCILE+"2025",G29_RECONCILE+"2026") else
                        "INVALID_EDITOR_WARNING_METADATA")
                row["EDIT_TRIAL_DONATION"] = trial if trial is not None else ""
                results.append(row)
                continue
            total = None
            reason = "EDIT_INPUT_REVIEW_REQUIRED"
            if evidence is not None:
                try:
                    if "INVALID_EDITOR_LEGACY_SOURCE_REIMPORT" in evidence["warnings"]:
                        fail("EDIT_SOURCE_REIMPORT_REQUIRED")
                    # A captured invalid/legacy G08 token is an original-
                    # reimport requirement, not a scenario. For the sole
                    # native source marker, do not display a model-derived G06
                    # before rejecting the uncertain source. Additional source
                    # warnings or original deduction guards keep their existing
                    # priority; normal V2 source reconciliation is unchanged.
                    if (evidence.get("original_g08_guard") == G08_GUARD_REIMPORT
                            and evidence.get("format") in ("PDF_TEXT", "PDF_PAGE_SELECTED")
                            and set(evidence.get("warnings", ())) <= {
                                "INCOMPLETE_OR_UNVERIFIED", "MULTIPAGE_SELECTED_PAGE_REVIEW"}
                            and evidence.get("source_deduction_guard") is None):
                        fail("EDIT_G08_SOURCE_REIMPORT_REQUIRED")
                    total = reconstruct_total(evidence, target_year)
                    source_hold = source_deduction_hold(evidence)
                    if source_hold is not None:
                        total = None
                        reason = source_hold
                except ValueError as exc:
                    candidate = str(exc)
                    reason = (candidate if len(candidate) <= 64 and
                              CODE.fullmatch(candidate) and
                              candidate.startswith("EDIT_")
                              else "EDIT_DEDUCTIONS_NOT_RECONCILED")
                except (TypeError, KeyError):
                    reason = "EDIT_DEDUCTIONS_NOT_RECONCILED"
            results.append(evaluated_row(page, hex_name, evidence,
                                          target_year, total, reason))
    if not results:
        fail("EDIT_EMPTY")
    try:
        write_batch_bridge(results, destination, create_only=True)
    except FileExistsError:
        fail("EDIT_FILES_INVALID")
    return len(results)
