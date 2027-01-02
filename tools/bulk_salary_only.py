"""Salary-only, slip-based *provisional* multi-person PDF list.

No identifiers or original document strings enter the bridge. The bulk mode
is deliberately narrower than the single-case Excel calculation:
other income, split taxation, complex family/housing situations => HOLD.
"""
from __future__ import annotations

import csv
import io
import os
import re
import tempfile
from pathlib import Path

from audit_salary_donation_limit import (
    BASIC, independent_nta_fifth_table_salary_income, independent_salary_ceiling,
    resident_income_levy_exemption_limit,
)
from audit_withholding_reconciliation import reconcile
from audit_insurance_deductions import _insurance_category, _new
from recipient_name import decode as decode_name

COLUMNS = (
    "PAGE", "YEAR", "SALARY_GROSS", "SALARY_INCOME", "TOTAL_DEDUCTIONS",
    "SOURCE_TAX", "SOCIAL_INSURANCE", "REFERENCE_LIMIT", "STATUS", "REASON",
)
# Backward-compatible report-aware bridge v2: existing v1 tests and loaders
# continue to work. Only local numeric model traces are persisted in K:R.
REPORT_COLUMNS = (
    "R_SOURCE_YEAR", "R_SOURCE_BASIC", "R_RESIDENT_DEDUCTIONS",
    "R_RESIDENT_TAXABLE", "R_RESIDENT_LEVY", "R_SPECIAL_RATIO_PPM",
    "R_SPECIAL_CAP", "R_MODEL_LOCALITY",
)
ALLOWED_MODEL_LOCALITIES = ("STANDARD", "DESIGNATED", "UNCERTAIN")
NAME_COLUMNS = ("RECIPIENT_NAME_HEX",)  # v3; never plaintext in TSV
FILING_COLUMNS = ("FILING_LIMIT",)  # v4; optional numeric comparison only
FILING_TRIAL_COLUMNS = ("FILING_TRIAL_DONATION", "FILING_TRIAL_BURDEN")  # v6; both-or-none
# v5 local-only detailed editor. Salary gross/income and tax amounts are
# ordinary input values, never totals. Only the derived G06 deduction total
# is intentionally excluded from editing and reconstructed on recalculation.
EDIT_FIELDS = (
    "salary_gross", "salary_reference", "income_tax_withheld", "social_insurance",
    "life_new", "life_old", "medical_care", "annuity_new", "annuity_old",
    "earthquake_deduction_reference", "old_long_premium_reference",
    "spouse_deduction_reference", "spouse_income_reference",
    "spouse_eligibility_flag", "under16_count", "special_relative_count",
    "special_relative_deduction_reference", "income_adjustment",
    "mortgage_credit", "mortgage_possible_credit", "mortgage_occupancy_year",
    "mortgage_claim_count",
    "dependent_general_count", "dependent_special_count",
    "dependent_elderly_count", "dependent_cohabiting_elderly_count",
    "under23_life_eligible_flag", "trial_donation",
)
EDIT_META = ("EDIT_SOURCE_YEAR", "EDIT_TARGET_YEAR", "EDIT_MUNI_CLASS",
             "EDIT_FORMAT", "EDIT_WARNINGS")
EDIT_COLUMNS = EDIT_META + tuple("EDIT_" + item.upper() for item in EDIT_FIELDS)


# Only fixed reader codes and bounded field-name suffixes may leave a
# source page. Arbitrary uppercase strings are not diagnostic evidence.
_SOURCE_WARNING_CODES = frozenset("""
BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW INCOMPLETE_OR_UNVERIFIED
INVALID_STRUCTURED_FIELD INVALID_MORTGAGE_OCCUPANCY_YEAR INVALID_SALARY_REFERENCE INVALID_SALARY
MORTGAGE_APPLIED_CREDIT_MISSING MORTGAGE_APPLIED_EXCEEDS_POSSIBLE MORTGAGE_OCCUPANCY_YEAR_MISSING
MORTGAGE_ZERO_FROM_ZERO_TAXABLE_INCOME MULTIPAGE_REQUIRES_REVIEW MULTIPAGE_SELECTED_PAGE_REVIEW
MULTIPLE_MORTGAGE_CREDITS_REQUIRE_REVIEW OCR_REQUIRES_VERIFICATION
SPECIAL_RELATIVE_REQUIRES_INCOME_DETAILS SPECIAL_RELATIVE_COUNT_MISSING SPECIAL_RELATIVE_COUNT_EXCEEDS_UI
SPOUSE_AGE_AND_INCOME_REVIEW UNSUPPORTED_G08_UNPARSED_AMOUNT UNSUPPORTED_G20_UNPARSED_COUNT
UNSUPPORTED_G26_UNPARSED_AMOUNT UNSUPPORTED_G46_UNOBSERVED_AMOUNT UNSUPPORTED_G46_UNPARSED_AMOUNT
UNSUPPORTED_G47_UNPARSED_AMOUNT UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW
UNSUPPORTED_G27_UNPARSED_AMOUNT UNSUPPORTED_G29_UNPARSED_AMOUNT UNSUPPORTED_G30_UNPARSED_AMOUNT UNSUPPORTED_G31_UNPARSED_AMOUNT
UNSUPPORTED_G32_UNPARSED_AMOUNT UNSUPPORTED_G33_UNPARSED_AMOUNT UNSUPPORTED_G34_UNPARSED_AMOUNT
UNSUPPORTED_MULTIFORM_RECIPIENT_REVIEW UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW
UNSUPPORTED_N01_OCCUPANCY_DATE_INCOMPLETE UNSUPPORTED_N01_OCCUPANCY_DATE_INVALID
UNSUPPORTED_NATIVE_UNASSIGNED_COUNT UNSUPPORTED_SPECIAL_RELATIVE_SUBORDINATE_COUNT
UNVERIFIED_SOURCE_ONLY UNVERIFIED_TERMINAL_PRINT YEAR_NOT_APPROVED
UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS
UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED
UNSUPPORTED_MULTIFORM_LAYOUT UNSUPPORTED_MULTIFORM_MARGIN UNSUPPORTED_MULTIFORM_TITLE
UNSUPPORTED_NATIVE_BODY_TEXT_UNREADABLE UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED
UNSUPPORTED_NATIVE_FORM_SCAN_BUDGET UNSUPPORTED_NATIVE_FORM_SCAN_LIMIT
UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE
UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW UNSUPPORTED_WIDOW_MARK_REVIEW
UNSUPPORTED_WITHHOLDING_REMARKS_LAYOUT_REVIEW UNSUPPORTED_WITHHOLDING_REMARKS_REVIEW
UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE UNVERIFIED_TERMINAL_FIELD_LAYOUT
UNVERIFIED_TERMINAL_OPPOSITE_HALF INVALID_EDITOR_WARNING_METADATA INVALID_EDITOR_WARNING_OVERFLOW
INVALID_EDITOR_LEGACY_SOURCE_REIMPORT INVALID_EDITOR_SOURCE_METADATA
""".split()) | frozenset(f"UNSUPPORTED_MULTIFORM_GRID_ANCHOR_{i}" for i in range(1,7))
_WARNING_FIELD_NAMES = frozenset(k.upper() for k in EDIT_FIELDS if k != "trial_donation") | {
    "DEDUCTIONS_REFERENCE", "LIFE_DEDUCTION_REFERENCE", "BASIC_REFERENCE",
    "EARTHQUAKE_PAID", "MORTGAGE_OCCUPANCY_DATE",
}
_SOURCE_WARNING_CODES |= frozenset(prefix+k for prefix in (
    "AMBIGUOUS_", "CONFLICT_", "INVALID_LABELLED_", "INVALID_MULTIFORM_", "INVALID_MULTIFORM_MISSING_")
    for k in _WARNING_FIELD_NAMES)

def source_warning_codes(warnings):
    if (not isinstance(warnings, list) or
            any(type(w) is not str or not 1 <= len(w) <= 64 or
                not re.fullmatch(r"[A-Za-z0-9_]+", w) or
                w.upper() not in _SOURCE_WARNING_CODES for w in warnings)):
        return None
    return [w.upper() for w in warnings]


def earthquake_payment_requires_review(fields):
    """Check supplied ordinary payment evidence, never infer or overwrite G28.

    A missing payment is not zero. With an explicit payment we cannot use
    a conflicting or absent positive deduction as though the payment were
    absent. Mixed contracts require individual review, not an allocation.
    """
    if "earthquake_paid" not in fields:
        return False
    paid = fields["earthquake_paid"]
    if type(paid) is not int or not 0 <= paid <= 10**12:
        return True
    old = fields.get("old_long_premium_reference", 0)
    if type(old) is not int or old != 0:
        return True
    if "earthquake_deduction_reference" not in fields:
        return paid != 0
    observed = fields["earthquake_deduction_reference"]
    return type(observed) is not int or observed != min(paid, 50_000)


def editor_warning_codes(warnings):
    """Preserve reader warning semantics within the fixed ASCII bridge.

    Reader codes may carry lowercase field identifiers. Never silently
    discard a fatal warning, or cut it in the middle to fit the cell.
    """
    if not isinstance(warnings, list):
        return "INVALID_EDITOR_WARNING_METADATA"
    normalized = []
    for warning in warnings:
        if (type(warning) is not str or len(warning) > 64 or
                not re.fullmatch(r"[A-Za-z0-9_]+", warning)):
            return "INVALID_EDITOR_WARNING_METADATA"
        code = warning.upper()
        if code not in normalized:
            normalized.append(code)
    joined = "|".join(normalized)
    return joined if len(joined) <= 250 else "INVALID_EDITOR_WARNING_OVERFLOW"



# Imported G08 mismatch provenance in the existing protected warning field.
# Old readers treat INVALID_ as HOLD; the wire itself is not authentication.
G08_GUARD_PREFIX = "INVALID_EDITOR_G08_"
G08_OLD_PREFIX = "INVALID_EDITOR_SOURCE_G08_"
G08_GUARD_REIMPORT = G08_GUARD_PREFIX + "REIMPORT"


def original_g08_guard(evidence, reference):
    # Reserved tags can only originate here, never from arbitrary reader
    # warning text. Such a collision stays re-import-only.
    warnings = evidence.get("warnings")
    if isinstance(warnings, list) and any(type(w) is str and
            w.upper().startswith((G08_GUARD_PREFIX, G08_OLD_PREFIX)) for w in warnings):
        return G08_GUARD_REIMPORT
    if (reference.get("status") != "HOLD" or
            reference.get("reason") != "SOURCE_TAX_NOT_RECONCILED" or
            evidence.get("format") not in ("PDF_TEXT", "PDF_PAGE_SELECTED")):
        return None
    fields = evidence.get("fields") or {}
    if any(fields.get(k) not in (None, 0) for k in
           ("mortgage_credit", "mortgage_possible_credit",
            "mortgage_occupancy_year", "mortgage_claim_count")):
        # The existing nonhousing token cannot establish the housing
        # deduction/withholding relationship. Require a fresh original
        # rather than projecting a new G08 from the incorrect source.
        return G08_GUARD_REIMPORT
    year, observed = evidence.get("year"), fields.get("income_tax_withheld")
    total = fields.get("deductions_reference")
    life = fields.get("life_deduction_reference") if "life_deduction_reference" in fields else None
    if (type(year) is not int or year not in (2025, 2026) or
            any(type(v) is not int or not 0 <= v < 10**12 for v in (observed, total)) or
            ("life_deduction_reference" in fields and (type(life) is not int or not 0 <= life < 10**12))):
        return G08_GUARD_REIMPORT
    # Preserve printed deduction totals too: an initial source-tax mismatch
    # may be caused by an inconsistent G06/G27, not by G08 itself.
    token = G08_GUARD_PREFIX + f"V2_{year}_{observed}_{total}_" + ("MISSING" if life is None else str(life))
    return token if len(token) <= 64 else G08_GUARD_REIMPORT


def retain_original_g08_guard(codes, tag):
    if tag is None:
        return codes
    combined = editor_warning_codes(([v for v in codes.split("|") if v] + [tag]))
    if combined == "INVALID_EDITOR_WARNING_OVERFLOW":
        # Never drop the fatal source status when the private wire is full.
        return "INVALID_EDITOR_WARNING_OVERFLOW|" + tag
    return combined


def year_order_diagnostic_warnings_clear(value):
    """New year-order reason cannot mask invalid or fatal editor warnings.

    Validate the exact serialized code list; unknown source details must
    never be inferred from this display-only diagnostic.
    """
    if type(value) is not str or len(value) > 250:
        return False
    if not value:
        return True
    fatal_prefixes = ("INVALID_", "CONFLICT_", "AMBIGUOUS_",
                      "UNSUPPORTED_", "UNVERIFIED_", "OCR_REQUIRES_VERIFICATION",
                      "YEAR_NOT_APPROVED")
    return all(re.fullmatch(r"[A-Z0-9_]{1,64}", code) and
               not code.startswith(fatal_prefixes) for code in value.split("|"))


SOURCE_DEDUCTION_HOLDS = {
    "MORTGAGE_LIFE_PREMIUM_REVIEW",
    "MORTGAGE_DEDUCTION_DETAIL_REVIEW",
}
SOURCE_GUARD_PREFIX = "EDITOR_ORIG_"
SOURCE_GUARD_SENTINEL = "INVALID_EDITOR_ORIG_GUARD_V1"


def _printed_amount_token(fields, key):
    if key not in fields:
        return "MISSING"
    value = fields[key]
    if type(value) is not int or not 0 <= value <= 10**12:
        return "INVALID"
    return str(value)


def source_deduction_guard_tags(evidence, source_reason):
    """Store printed values as provenance, not as editable deductions."""
    if source_reason not in SOURCE_DEDUCTION_HOLDS:
        return []
    fields = evidence.get("fields") or {}
    return [
        SOURCE_GUARD_SENTINEL,  # older editor executables must fail closed
        SOURCE_GUARD_PREFIX + "V1",
        SOURCE_GUARD_PREFIX + "YEAR_" + (
            str(evidence["year"]) if type(evidence.get("year")) is int
            and evidence["year"] in (2025, 2026) else "INVALID"),
        SOURCE_GUARD_PREFIX + "G06_" + _printed_amount_token(fields, "deductions_reference"),
        SOURCE_GUARD_PREFIX + "G27_" + _printed_amount_token(fields, "life_deduction_reference"),
        SOURCE_GUARD_PREFIX + "REASON_" + source_reason,
    ]


EDITOR_ACCEPTED_SOURCE = ("PDF_TEXT", "PDF_PAGE_SELECTED", "STRUCTURED_JSON",
                          "STRUCTURED_TEXT", "TEXT_LABELS")
EDITOR_DISPLAY_SOURCE = EDITOR_ACCEPTED_SOURCE + (
    "IMAGE_OCR", "SCAN_OCR", "SCAN_OCR_PAGE_SELECTED", "MULTIPAGE_REVIEW")


def pack_editor_source(evidence, target_year, *, source_hold_reason=None):
    """Whitelisted, source-annotated inputs; never original PDF or address."""
    fields = evidence.get("fields") or {}
    hint = evidence.get("municipality_hint")
    warnings = evidence.get("warnings")
    prior_tags = evidence.get("source_guard_tags")
    invalid = not isinstance(fields, dict) or (hint is not None and not isinstance(hint, dict))
    if not isinstance(fields, dict):
        fields = {}
    hint = hint if isinstance(hint, dict) else {}
    if "class" in hint and type(hint["class"]) is not str:
        invalid = True
    def numeric(value):
        # The existing editor wire parser accepts at most 12 digits, not
        # the source/display bridge's one-trillion upper endpoint.
        # Preserve the printed overview, but never promote the uneditable
        # endpoint via a truncated or blank-to-zero edit value.
        return type(value) is int and 0 <= value < 10**12
    safe_fields = {}
    for key in EDIT_FIELDS:
        if key == "trial_donation" or key not in fields:
            safe_fields[key] = ""
        elif numeric(fields[key]):
            safe_fields[key] = fields[key]
        else:
            # Retain no malformed value or customer text. A fatal marker
            # ensures the edited row cannot be promoted by blank-to-zero.
            safe_fields[key] = ""
            invalid = True
    source_year = evidence.get("year")
    if type(source_year) is not int or source_year not in (2025, 2026):
        invalid = True
    format_code = evidence.get("format", "")
    if format_code not in EDITOR_ACCEPTED_SOURCE:
        invalid = True
    if format_code not in EDITOR_DISPLAY_SOURCE:
        format_code = ""
    clean_warnings = source_warning_codes(warnings)
    if clean_warnings is None:
        # Preserve known diagnostics independently from untrusted tokens,
        # and independently from the original printed-value guard.
        clean_warnings = []
        if isinstance(warnings, list):
            for warning in warnings:
                one = source_warning_codes([warning])
                if one is not None and one[0] not in clean_warnings:
                    clean_warnings.extend(one)
        clean_warnings.append("INVALID_EDITOR_WARNING_METADATA")
    # The edit wire does not carry the payment. Keep the conflict after a
    # no-edit roundtrip rather than silently calculating from G28 alone.
    if earthquake_payment_requires_review(fields):
        clean_warnings.append("CONFLICT_EARTHQUAKE_PAID")
    # The automatic route can reject a printed G06 shortfall before its
    # detailed deduction reconciliation. This is the same original-total
    # contradiction: the editor does not expose G06 as an editable field.
    # Bind the actual printed figure to the existing guard vocabulary.
    if source_hold_reason == "SOURCE_DEDUCTIONS_INCONSISTENT":
        source_hold_reason = "MORTGAGE_DEDUCTION_DETAIL_REVIEW"
    tags = []
    if prior_tags is not None:
        # Previously captured provenance must be canonical, not just
        # identifier-shaped. Reject arbitrary text even from a malformed
        # reconstructed editor record. Never copy unknown source tokens.
        amount = r"(?:0|[1-9][0-9]{0,11}|1000000000000|MISSING|INVALID)"
        valid_tags = (
            isinstance(prior_tags, list) and all(type(t) is str for t in prior_tags)
            and (not prior_tags or (
                len(prior_tags) == 6 and prior_tags[0] == SOURCE_GUARD_SENTINEL
                and prior_tags[1] == SOURCE_GUARD_PREFIX + "V1"
                and prior_tags[2] in (SOURCE_GUARD_PREFIX + "YEAR_2025",
                                     SOURCE_GUARD_PREFIX + "YEAR_2026")
                and re.fullmatch(SOURCE_GUARD_PREFIX + "G06_" + amount, prior_tags[3])
                and re.fullmatch(SOURCE_GUARD_PREFIX + "G27_" + amount, prior_tags[4])
                and prior_tags[5] in {SOURCE_GUARD_PREFIX + "REASON_" + r
                                      for r in SOURCE_DEDUCTION_HOLDS})))
        if valid_tags:
            tags = prior_tags
        else:
            clean_warnings.append("INVALID_EDITOR_SOURCE_METADATA")
    else:
        tags = source_deduction_guard_tags(evidence, source_hold_reason)
    # A reviewed basic-deduction (G46) mismatch or missing native value is
    # not editable: reconstruct_total derives it and cannot check the
    # original. Use the existing re-import gate, not a new wire schema.
    if source_hold_reason == "MORTGAGE_BASIC_DEDUCTION_REVIEW":
        clean_warnings.append("INVALID_EDITOR_LEGACY_SOURCE_REIMPORT")
    if invalid:
        clean_warnings.append("INVALID_EDITOR_WARNING_METADATA")
    codes = editor_warning_codes(clean_warnings + tags)
    if codes == "INVALID_EDITOR_WARNING_OVERFLOW":
        # Keep the original guard and the import-origin metadata HOLD
        # even when the warning list does not fit. Without the latter,
        # a valid display-only OCR/year row would stop healthy siblings
        # on re-edit. Both fixed markers plus the longest bounded valid
        # six-tag guard occupy no more than 241 characters.
        essential = ["INVALID_EDITOR_WARNING_OVERFLOW"]
        if "INVALID_EDITOR_WARNING_METADATA" in clean_warnings:
            essential.append("INVALID_EDITOR_WARNING_METADATA")
        if "INVALID_EDITOR_SOURCE_METADATA" in clean_warnings and not tags:
            essential.append("INVALID_EDITOR_SOURCE_METADATA")
        if "INVALID_EDITOR_LEGACY_SOURCE_REIMPORT" in clean_warnings and not tags:
            essential.append("INVALID_EDITOR_LEGACY_SOURCE_REIMPORT")
        codes = editor_warning_codes(essential + tags)
    return {
        **{"EDIT_SOURCE_YEAR": source_year if numeric(source_year) else "",
           "EDIT_TARGET_YEAR": target_year if numeric(target_year) else "",
           "EDIT_MUNI_CLASS": hint.get("class", "UNCERTAIN")
            if hint.get("class") in ("STANDARD", "DESIGNATED", "SPECIAL")
            else "UNCERTAIN",
           "EDIT_FORMAT": format_code,
           "EDIT_WARNINGS": codes},
        **{"EDIT_" + key.upper(): value for key, value in safe_fields.items()},
    }

REQUIRED = (
    "salary_gross", "salary_reference", "deductions_reference",
    "income_tax_withheld", "social_insurance", "basic_reference",
)
# Selected-page HOLD and its generic marker are structural: one person's
# source is still independently read but cannot become an approved case.
ALLOWED_SOURCE_WARNINGS = {
    "MULTIPAGE_SELECTED_PAGE_REVIEW", "INCOMPLETE_OR_UNVERIFIED",
}
COMPLEX_FIELDS = {
    "earthquake_paid", "earthquake_deduction_reference", "old_long_premium_reference",
    "mortgage_credit",
    "mortgage_possible_credit", "mortgage_claim_count",
    "mortgage_occupancy_year", "spouse_income_reference",
    "special_relative_count", "special_relative_deduction_reference",
    "income_adjustment",
    # This narrow direct route reconciles social + basic + insurance only.
    # Never use an adult dependent as age evidence and then omit their
    # deduction or headcount. The detailed route handles reviewed claims.
    "dependent_general_count", "dependent_special_count", "dependent_elderly_count",
    "dependent_cohabiting_elderly_count", "spouse_deduction_reference",
    "spouse_eligibility_flag",
}


def _life_deductions(fields: dict, *, year=2025, eligible_under23=False) -> tuple[int, int]:
    """Compute insurance relief from the five *paid premium* boxes.

    Earthquake cases remain outside batch mode, since the slip alone does
    not distinguish old-long-term contracts and paid premiums.
    The national result must reconcile to G27 before resident use.
    """
    if year not in (2025, 2026) or type(eligible_under23) is not bool or (year != 2026 and eligible_under23):
        raise ValueError("UNAPPROVED_LIFE_DEDUCTION_YEAR")
    amounts = [fields.get(key, 0) for key in
               ("life_new", "life_old", "medical_care", "annuity_new",
                "annuity_old")]
    if any(type(x) is not int or not 0 <= x <= 10**9 for x in amounts):
        raise ValueError("INVALID_LIFE_PREMIUM")
    life_new, life_old, care, annuity_new, annuity_old = amounts
    results = []
    for resident in (False, True):
        total = (
            _insurance_category(life_new, life_old, resident=resident,
                                eligible_2026_under23=(eligible_under23 and not resident))
            + _new(care, resident=resident)
            + _insurance_category(annuity_new, annuity_old, resident=resident)
        )
        results.append(min(total, 70_000 if resident else 120_000))
    return results[0], results[1]


# Diagnostic display only, never admission or tax calculation. Explicit
# known reader enums only: an unknown/free-text value is not shown verbatim.
NATIVE_REVIEW_REASONS = {
    "AMBIGUOUS_special_relative_count": "PDF_SPECIAL_RELATIVE_BOX_REVIEW",
    "AMBIGUOUS_special_relative_deduction_reference": "PDF_SPECIAL_RELATIVE_BOX_REVIEW",
    # A number near a box is not proof that it belongs to that box.
    "UNSUPPORTED_NATIVE_UNASSIGNED_COUNT": "PDF_COUNT_BOX_REVIEW",
    "UNSUPPORTED_G20_UNPARSED_COUNT": "PDF_G20_COUNT_REVIEW",
    "INVALID_MULTIFORM_under16_count": "PDF_G20_COUNT_REVIEW",
    "UNSUPPORTED_G08_UNPARSED_AMOUNT": "PDF_SOURCE_TAX_REVIEW",
    "INVALID_MULTIFORM_income_tax_withheld": "PDF_SOURCE_TAX_REVIEW",
    "UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE": "PDF_RELIEF_TEXT_REVIEW",
    "UNSUPPORTED_WIDOW_MARK_REVIEW": "PDF_WIDOW_MARK_REVIEW",
    "UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW": "PDF_SINGLE_PARENT_MARK_REVIEW",
    "UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT": "PDF_RELIEF_MARK_REVIEW",
    "UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS": "PDF_RELIEF_MARK_REVIEW",
    "UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW": "PDF_RELIEF_MARK_REVIEW",
    "UNSUPPORTED_WITHHOLDING_REMARKS_TEXT_UNREADABLE": "PDF_REMARKS_TEXT_REVIEW",
    "UNSUPPORTED_G26_INCLUDED_AMOUNT_UNVERIFIED": "PDF_G26_INCLUDED_REVIEW",
    "UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW": "PDF_G26_INCLUDED_REVIEW",
    "UNSUPPORTED_G26_UNPARSED_AMOUNT": "PDF_G26_INCLUDED_REVIEW",
    "INVALID_MULTIFORM_social_insurance": "PDF_G26_INCLUDED_REVIEW",
    "UNSUPPORTED_G46_UNPARSED_AMOUNT": "PDF_G46_AMOUNT_REVIEW",
    "UNSUPPORTED_G46_UNOBSERVED_AMOUNT": "PDF_G46_AMOUNT_REVIEW",
    "UNSUPPORTED_G47_UNPARSED_AMOUNT": "PDF_G47_AMOUNT_REVIEW",
    "INVALID_LABELLED_basic_reference": "PDF_G46_AMOUNT_REVIEW",
    "INVALID_LABELLED_income_adjustment": "PDF_G47_AMOUNT_REVIEW",
    "INVALID_MULTIFORM_basic_reference": "PDF_G46_AMOUNT_REVIEW",
    "INVALID_MULTIFORM_income_adjustment": "PDF_G47_AMOUNT_REVIEW",
    "UNSUPPORTED_NATIVE_FORM_SCAN_LIMIT": "PDF_FORM_DEPTH_REVIEW",
    "UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED": "PDF_FORM_SCOPE_REVIEW",
    "UNSUPPORTED_NATIVE_FORM_SCAN_BUDGET": "PDF_FORM_BUDGET_REVIEW",
}


def native_hold_reason(evidence: dict) -> str:
    if evidence.get("format") not in ("PDF_TEXT", "PDF_PAGE_SELECTED"):
        return "AUTO_SOURCE_HOLD"
    warnings = evidence.get("warnings")
    if not isinstance(warnings, list) or any(type(w) is not str for w in warnings):
        return "AUTO_SOURCE_HOLD"
    known = {NATIVE_REVIEW_REASONS[w] for w in warnings if w in NATIVE_REVIEW_REASONS}
    unknown = set(warnings) - NATIVE_REVIEW_REASONS.keys() - ALLOWED_SOURCE_WARNINGS
    if not known:
        return "AUTO_SOURCE_HOLD"
    # A reader version may omit a specific diagnostic for another unreadable
    # required box (e.g. G08). Do not present the optional family boxes as the
    # only problem when the actual source amounts are incomplete.
    fields = evidence.get("fields")
    if known == {"PDF_SPECIAL_RELATIVE_BOX_REVIEW"} and isinstance(fields, dict):
        if any(type(fields.get(key)) is not int for key in (
                "salary_gross", "salary_reference", "deductions_reference",
                "income_tax_withheld", "social_insurance")):
            return "PDF_MULTIPLE_SOURCE_REVIEW"
    # A two-up source may additionally fail full G06 reconstruction.
    # Name the observed mark and the deduction check together; never
    # suppress a distinct or unrecognized warning or infer eligibility.
    if unknown == {"UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW"}:
        if known == {"PDF_WIDOW_MARK_REVIEW"}:
            return "PDF_WIDOW_AND_DEDUCTIONS_REVIEW"
        if known == {"PDF_SINGLE_PARENT_MARK_REVIEW"}:
            return "PDF_SINGLE_PARENT_AND_DEDUCTIONS_REVIEW"
        if known == {"PDF_G26_INCLUDED_REVIEW"}:
            return "PDF_SOCIAL_AND_DEDUCTIONS_REVIEW"
    # The existing two-up source-tax consistency warning alone retains the
    # established SOURCE_TAX_NOT_RECONCILED priority. Only alongside a
    # specific unreadable G08 enum is it supporting context, not a new reason.
    if (unknown == {"UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW"}
            and known == {"PDF_SOURCE_TAX_REVIEW"}):
        return "PDF_SOURCE_TAX_REVIEW"
    if unknown or len(known) > 1:
        return "PDF_MULTIPLE_SOURCE_REVIEW"
    return next(iter(known))


def evaluate_page(page: int, evidence: dict) -> dict:
    """Return a whitelisted numeric row; never promise a verified tax limit."""
    if not isinstance(evidence, dict):
        evidence = {}
    fields = evidence.get("fields") or {}
    if not isinstance(fields, dict):
        fields = {}
    year = evidence.get("year")
    row = {
        "PAGE": page,
        "YEAR": year if type(year) is int and year in (2025, 2026) else "",
        "SALARY_GROSS": fields.get("salary_gross", ""),
        "SALARY_INCOME": fields.get("salary_reference", ""),
        "TOTAL_DEDUCTIONS": fields.get("deductions_reference", ""),
        "SOURCE_TAX": fields.get("income_tax_withheld", ""),
        "SOCIAL_INSURANCE": fields.get("social_insurance", ""),
        "REFERENCE_LIMIT": "",
        "STATUS": "HOLD",
        "REASON": "UNSUPPORTED_OR_UNVERIFIED",
    }
    for key in ("SALARY_GROSS", "SALARY_INCOME", "TOTAL_DEDUCTIONS",
                "SOURCE_TAX", "SOCIAL_INSURANCE"):
        if type(row[key]) is not int or not 0 <= row[key] <= 10**12:
            row[key] = ""
    if row["YEAR"] == "":
        row["REASON"] = "YEAR_UNREADABLE"
        return row
    if any(k not in fields or type(fields[k]) is not int for k in REQUIRED):
        row["REASON"] = "REQUIRED_FIELDS_MISSING"
        return row
    if (not isinstance(evidence.get("warnings"), list)
            or any(type(w) is not str or not w for w in evidence["warnings"])):
        row["REASON"] = "SOURCE_WARNINGS_MISSING"
        return row
    extra_warnings = set(evidence["warnings"]) - ALLOWED_SOURCE_WARNINGS
    # Only a physically blank social-insurance box may be relaxed for a
    # salary income below the universal ¥450k income-levy exemption.
    if extra_warnings and extra_warnings != {
            "BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW"}:
        row["REASON"] = "SOURCE_REVIEW_REQUIRED"
        return row
    if any(k in fields and (type(fields[k]) is not int or fields[k] != 0)
           for k in COMPLEX_FIELDS):
        row["REASON"] = "COMPLEX_DEDUCTIONS_SINGLE_ONLY"
        return row
    salary_income = fields["salary_reference"]
    salary_gross = fields["salary_gross"]
    if salary_gross > 20_000_000 or salary_income > 25_000_000:
        row["REASON"] = "HIGH_INCOME_SINGLE_ONLY"
        return row
    if salary_income != independent_nta_fifth_table_salary_income(year, salary_gross):
        row["REASON"] = "SALARY_REFERENCE_NOT_RECONCILED"
        return row
    # Check the original year's G46 before the low-income blank-G26 shortcut.
    basic = next((v for limit, v in BASIC[year] if salary_income <= limit), None)
    if basic is None or fields["basic_reference"] != basic:
        row["REASON"] = "MORTGAGE_BASIC_DEDUCTION_REVIEW"
        return row
    if extra_warnings:
        # A visibly blank G26 is a limited zero-premium hypothesis, not
        # evidence that unrelated deduction boxes are consistent. Continue
        # through the normal G27, G06, source-tax and family checks below.
        if (salary_income > 450_000 or fields["income_tax_withheld"] != 0
                or fields["social_insurance"] != 0):
            row["REASON"] = "SOURCE_REVIEW_REQUIRED"
            return row
        if ("life_deduction_reference" in fields
                and type(fields["life_deduction_reference"]) is not int):
            row["REASON"] = "LIFE_DEDUCTION_NOT_RECONCILED"
            return row
        if ("old_long_premium_reference" in fields
                and (type(fields["old_long_premium_reference"]) is not int
                     or fields["old_long_premium_reference"] != 0)):
            row["REASON"] = "COMPLEX_DEDUCTIONS_SINGLE_ONLY"
            return row
    try:
        if year == 2026 and fields.get("life_new", 0):
            # The direct batch route used the 2025 default even on 2026 slips.
            # Consume the same explicit age evidence as the detailed route.
            from batch_source_deductions import (confirmed_life_deductions,
                                                 reviewed_family_details)
            family = reviewed_family_details(fields, year, year)
            national_life, resident_life = confirmed_life_deductions(fields, year, family)
        else:
            national_life, resident_life = _life_deductions(fields, year=year)
    except ValueError:
        row["REASON"] = "LIFE_PREMIUM_SINGLE_ONLY"
        return row
    source_life = fields.get("life_deduction_reference", 0)
    if type(source_life) is not int or source_life != national_life:
        row["REASON"] = "LIFE_DEDUCTION_NOT_RECONCILED"
        return row
    if fields["deductions_reference"] != fields["social_insurance"] + basic + national_life:
        row["REASON"] = "NATIONAL_DEDUCTIONS_SINGLE_ONLY"
        return row
    if reconcile(year, fields)["source_tax"] != "MATCH":
        row["REASON"] = "SOURCE_TAX_NOT_RECONCILED"
        return row
    under16 = fields.get("under16_count")
    if "under16_count" in fields and (type(under16) is not int or
                                     not 0 <= under16 <= 30):
        row["REASON"] = "UNDER16_REVIEW_REQUIRED"
        return row
    # A salary income <=450k is universally below the ordinary income-levy
    # exemption. Higher income may be exempt depending on under-16 children;
    # do not fabricate zero children if the PDF omitted the count entirely.
    if salary_income <= 450_000 or (
            under16 is not None and salary_income <=
            resident_income_levy_exemption_limit(under16)):
        row["REFERENCE_LIMIT"] = 0
        row["STATUS"] = "PROVISIONAL"
        row["REASON"] = "INCOME_LEVY_EXEMPT_SALARY_ONLY"
        return row
    if under16 is None and salary_income <= 2_520_000:
        row["REASON"] = "FAMILY_EXEMPTION_MAY_APPLY"
        return row
    try:
        values = [
            independent_salary_ceiling(
                year=year, salary_income=salary_income,
                resident_deductions=(
                    fields["social_insurance"] + 430_000 + resident_life),
                personal_difference=50_000, municipality=place,
            )["thousand_yen_reference"]
            for place in ("standard", "designated")
        ]
    except ValueError:
        row["REASON"] = "RESIDENT_TAX_SINGLE_ONLY"
        return row
    if values[0] != values[1]:
        row["REASON"] = "MUNICIPALITY_UNCERTAIN"
        return row
    row["REFERENCE_LIMIT"] = values[0]
    row["STATUS"] = "PROVISIONAL"
    row["REASON"] = "SALARY_ONLY_HYPOTHESIS"
    return row


# Preserve the narrowly observed native original G29 contradiction over
# re-edit. A scenario may proceed only when its explicitly entered G29
# independently agrees with source-year tax and an entered possible credit.
G29_RECONCILE = "INVALID_EDITOR_G29_RECONCILE_"


def original_g29_guard(evidence, reference):
    if (evidence.get("format") not in ("PDF_TEXT","PDF_PAGE_SELECTED") or
            reference.get("status") != "HOLD" or
            reference.get("reason") != "MORTGAGE_ONE_STOP_REQUIRES_INDIVIDUAL_REVIEW" or
            not isinstance(evidence.get("warnings"),list) or
            any(type(w) is not str for w in evidence["warnings"]) or
            set(evidence["warnings"]) - ALLOWED_SOURCE_WARNINGS):
        return None
    f=evidence.get("fields") or {}
    values=[f.get(k) for k in ("salary_reference","deductions_reference","mortgage_credit","mortgage_possible_credit","mortgage_occupancy_year","mortgage_claim_count")]
    year=evidence.get("year")
    if (type(year) is not int or year not in (2025,2026) or
            any(type(v) is not int or not 0 <= v <= 10**12 for v in values)):
        return None
    salary,total,applied,possible,occupancy,claims=values
    if not (claims==1 and 2023<=occupancy<year and 0<=applied<=possible<=100_000_000 and possible>0):
        return None
    from audit_withholding_reconciliation import progressive_income_tax
    expected=min(possible,progressive_income_tax(max(0,salary-total)//1000*1000))
    return G29_RECONCILE+str(year) if applied!=expected else None


def all_page_rows(path: Path, target_year=None) -> list[dict]:
    """Read all pages independently. One damaged page cannot mix taxpayers."""
    from withholding_reader import PdfBatchSnapshot, extract, pdf_page_count
    from automatic_slip_reference import make_automatic_reference
    if target_year is not None and target_year not in (2025, 2026):
        raise ValueError("UNAPPROVED_BATCH_TARGET_YEAR")
    path = Path(path)
    if path.suffix.lower() != ".pdf":
        raise ValueError("BATCH_REQUIRES_PDF")
    snapshot = PdfBatchSnapshot(path)
    count = pdf_page_count(path, pdf_snapshot=snapshot)
    if not 1 <= count <= 100:
        raise ValueError("INVALID_BATCH_PAGE_COUNT")
    rows = []
    for page in range(1, count + 1):
        try:
            result = extract(path, page_number=page,
                             include_recipient_name=(target_year is not None),
                             pdf_snapshot=snapshot)
            row = evaluate_page(page, result)
            if target_year is not None:
                reference = make_automatic_reference(result, target_year)
                row["YEAR"] = target_year
                row.update({name: "" for name in REPORT_COLUMNS})
                row["RECIPIENT_NAME_HEX"] = result.get("recipient_name_hex", "")
                # Validate the private wire name within this page's failure
                # boundary, not after a healthy sibling has been prepared.
                if row["RECIPIENT_NAME_HEX"] != "":
                    decode_name(row["RECIPIENT_NAME_HEX"])
                row["FILING_LIMIT"] = ""
                row.update({key: "" for key in FILING_TRIAL_COLUMNS})
                row.update(pack_editor_source(
                    result, target_year, source_hold_reason=(
                        reference.get("reason") if reference["status"] == "HOLD" else None)))
                row["EDIT_WARNINGS"] = retain_original_g08_guard(
                    row["EDIT_WARNINGS"], original_g08_guard(result, reference))
                row["EDIT_WARNINGS"] = retain_original_g08_guard(
                    row["EDIT_WARNINGS"], original_g29_guard(result, reference))
                if reference["status"] == "AUTO_REFERENCE":
                    row["SALARY_INCOME"] = reference["salary_income"]
                    row["REFERENCE_LIMIT"] = reference["limit"]
                    row["STATUS"] = "PROVISIONAL"
                    if reference.get("mortgage_mode"):
                        row["REASON"] = (
                            "AUTO_ONE_STOP_HOUSING_SPOUSE_INFERRED"
                            if "SOURCE_SPOUSE_DEDUCTION_INFERRED_FROM_TOTAL"
                            in reference.get("reason", "")
                            else "AUTO_ONE_STOP_HOUSING")
                    else:
                        row["REASON"] = "AUTO_SOURCE_ASSUMPTION"
                    comparison = reference.get("filing_limit")
                    if comparison is not None:
                        row["FILING_LIMIT"] = comparison
                    if reference.get("filing_trial_donation") is not None and reference.get("filing_trial_burden") is not None:
                        row["FILING_TRIAL_DONATION"] = reference["filing_trial_donation"]
                        row["FILING_TRIAL_BURDEN"] = reference["filing_trial_burden"]
                    row.update(reference["report_trace"])
                else:
                    row["REFERENCE_LIMIT"] = ""
                    row["STATUS"] = "HOLD"
                    reviewed = {
                        "SALARY_REFERENCE_NOT_RECONCILED",
                        "SALARY_ADJUSTMENT_FAMILY_REVIEW",
                        "SOURCE_TAX_NOT_RECONCILED",
                        "MORTGAGE_POSSIBLE_AMOUNT_MISSING",
                        "MORTGAGE_DEDUCTION_DETAIL_REVIEW",
                        "MORTGAGE_BASIC_DEDUCTION_REVIEW",
                        "MORTGAGE_LIFE_PREMIUM_REVIEW",
                        "MORTGAGE_EARTHQUAKE_REVIEW",
                        "MORTGAGE_SPOUSE_DEDUCTION_REVIEW",
                        "MORTGAGE_FAMILY_DEDUCTION_REVIEW",
                        "MORTGAGE_OCCUPANCY_CLASS_REVIEW",
                        "MORTGAGE_NEXT_YEAR_REVIEW",
                        "MORTGAGE_LOCAL_TAX_REVIEW",
                        "MORTGAGE_ONE_STOP_REQUIRES_INDIVIDUAL_REVIEW",
                    }
                    code = reference.get("reason")
                    row["REASON"] = (
                        code if isinstance(code, str) and code in reviewed
                        else native_hold_reason(result))
            rows.append(row)
        except Exception:
            # Do not write the exception, PDF text, name, amount, or filename.
            row = {key: (page if key == "PAGE" else
                         "HOLD" if key == "STATUS" else
                         "PAGE_READ_ERROR" if key == "REASON" else "")
                   for key in COLUMNS}
            if target_year is not None:
                row.update({name: "" for name in REPORT_COLUMNS})
                row["RECIPIENT_NAME_HEX"] = ""
                row["FILING_LIMIT"] = ""
                row.update({key: "" for key in FILING_TRIAL_COLUMNS})
                row.update({key: "" for key in EDIT_COLUMNS})
            rows.append(row)
    return rows


# Mirror the fixed Excel BatchReasonLabel vocabulary. Never serialize a
# malformed header/amount or unrecognized diagnostic into a replacement TSV.
_BATCH_WIRE_REASONS = frozenset("""
AUTO_ONE_STOP_HOUSING
AUTO_ONE_STOP_HOUSING_SPOUSE_INFERRED
AUTO_SOURCE_ASSUMPTION
AUTO_SOURCE_HOLD
COMPLEX_DEDUCTIONS_SINGLE_ONLY
EDIT_BASIC_DEDUCTION_OUTSIDE_SCOPE
EDIT_DEDUCTIONS_NOT_RECONCILED
EDIT_EARTHQUAKE_PREMIUM_REVIEW
EDIT_FAMILY_DEDUCTION_REVIEW
EDIT_FIRST_YEAR_FILING_ONLY
EDIT_INCOME_ADJUSTMENT_INVALID
EDIT_INCOME_ADJUSTMENT_REVIEW
EDIT_INPUT_REVIEW_REQUIRED
EDIT_LIFE_PREMIUM_INVALID
EDIT_MORTGAGE_POSSIBLE_REQUIRED
EDIT_REQUIRED_FIELDS_MISSING
EDIT_SALARY_INCOME_MISMATCH
EDIT_SALARY_OUTSIDE_SUPPORTED_SCOPE
EDIT_SCENARIO
EDIT_SCENARIO_HOUSING
EDIT_SOURCE_REIMPORT_REQUIRED
EDIT_G08_SOURCE_REIMPORT_REQUIRED
EDIT_SOURCE_OR_MUNICIPALITY_INVALID
EDIT_YEAR_INVALID
EDIT_SOURCE_TAX_MISMATCH
EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW
EDIT_SOURCE_YEAR_AFTER_TARGET
EDIT_SPECIAL_RELATIVE_REVIEW
EDIT_SPOUSE_DEDUCTION_REVIEW
FAMILY_EXEMPTION_MAY_APPLY
HIGH_INCOME_SINGLE_ONLY
INCOME_LEVY_EXEMPT_SALARY_ONLY
LIFE_DEDUCTION_NOT_RECONCILED
LIFE_PREMIUM_SINGLE_ONLY
MORTGAGE_BASIC_DEDUCTION_REVIEW
MORTGAGE_DEDUCTION_DETAIL_REVIEW
MORTGAGE_EARTHQUAKE_REVIEW
MORTGAGE_FAMILY_DEDUCTION_REVIEW
MORTGAGE_FIRST_YEAR_FILING_REVIEW
MORTGAGE_LIFE_PREMIUM_REVIEW
MORTGAGE_LOCAL_TAX_REVIEW
MORTGAGE_NEXT_YEAR_REVIEW
MORTGAGE_OCCUPANCY_CLASS_REVIEW
MORTGAGE_ONE_STOP_REQUIRES_INDIVIDUAL_REVIEW
MORTGAGE_POSSIBLE_AMOUNT_MISSING
MORTGAGE_SPOUSE_DEDUCTION_REVIEW
MUNICIPALITY_UNCERTAIN
NATIONAL_DEDUCTIONS_SINGLE_ONLY
PAGE_READ_ERROR
PDF_COUNT_BOX_REVIEW
PDF_FORM_BUDGET_REVIEW
PDF_FORM_DEPTH_REVIEW
PDF_FORM_SCOPE_REVIEW
PDF_G20_COUNT_REVIEW
PDF_G26_INCLUDED_REVIEW
PDF_G46_AMOUNT_REVIEW
PDF_G47_AMOUNT_REVIEW
PDF_MULTIPLE_SOURCE_REVIEW
PDF_RELIEF_MARK_REVIEW
PDF_RELIEF_TEXT_REVIEW
PDF_REMARKS_TEXT_REVIEW
PDF_SINGLE_PARENT_AND_DEDUCTIONS_REVIEW
PDF_SINGLE_PARENT_MARK_REVIEW
PDF_SOCIAL_AND_DEDUCTIONS_REVIEW
PDF_SOURCE_TAX_REVIEW
PDF_SPECIAL_RELATIVE_BOX_REVIEW
PDF_WIDOW_AND_DEDUCTIONS_REVIEW
PDF_WIDOW_MARK_REVIEW
REQUIRED_FIELDS_MISSING
RESIDENT_TAX_SINGLE_ONLY
SALARY_ADJUSTMENT_FAMILY_REVIEW
SALARY_ONLY_HYPOTHESIS
SALARY_REFERENCE_NOT_RECONCILED
SOURCE_REVIEW_REQUIRED
SOURCE_TAX_NOT_RECONCILED
SOURCE_WARNINGS_MISSING
UNDER16_REVIEW_REQUIRED
UNSUPPORTED_OR_UNVERIFIED
YEAR_UNREADABLE
""".split())
_BATCH_FIELD_HOLD_REASONS = frozenset(("PDF_G26_INCLUDED_REVIEW",
    "PDF_G46_AMOUNT_REVIEW", "PDF_G47_AMOUNT_REVIEW", "PDF_G20_COUNT_REVIEW",
    "UNDER16_REVIEW_REQUIRED", "PDF_COUNT_BOX_REVIEW", "PDF_SOURCE_TAX_REVIEW",
    "EDIT_YEAR_INVALID", "EDIT_SOURCE_OR_MUNICIPALITY_INVALID",
    "PDF_SPECIAL_RELATIVE_BOX_REVIEW", "EDIT_G08_SOURCE_REIMPORT_REQUIRED"))


def _validate_batch_base(row):
    status, reason = row.get("STATUS"), row.get("REASON")
    if type(reason) is not str or reason not in _BATCH_WIRE_REASONS:
        raise ValueError("INVALID_BATCH_REASON")
    if reason in _BATCH_FIELD_HOLD_REASONS and status != "HOLD":
        raise ValueError("FIELD_DIAGNOSTIC_REQUIRES_HOLD")
    _validate_core_numeric(row)


def _validate_core_numeric(row):
    """Keep the core TSV fields typed; never coerce an uncertain amount."""
    status, reason = row.get("STATUS"), row.get("REASON")
    year = row.get("YEAR", "")
    if not (type(year) is int and year in (2025, 2026)) and not (
            status == "HOLD" and year in ("", None)):
        raise ValueError("INVALID_BATCH_YEAR")
    for key in COLUMNS[2:7]:
        value = row.get(key, "")
        if type(value) is int and 0 <= value <= 10**12:
            continue
        if value in ("", None) and status == "HOLD":
            continue
        raise ValueError("INVALID_BATCH_AMOUNT")
    reference = row.get("REFERENCE_LIMIT", "")
    if status == "HOLD":
        if reference not in ("", None):
            raise ValueError("HOLD_WITH_REFERENCE_LIMIT")
    elif reason == "EDIT_FIRST_YEAR_FILING_ONLY":
        # The existing filing-only gate below checks the blank reference
        # against the exact source/target and filing comparison conditions.
        if reference not in ("", None):
            raise ValueError("INVALID_FIRST_YEAR_FILING_ONLY")
    elif (type(reference) is not int or not 0 <= reference <= 10**9
          or reference % 1000):
        raise ValueError("INVALID_BATCH_REFERENCE_LIMIT")


def write_batch_bridge(rows: list[dict], output: Path, *, create_only: bool = False) -> None:
    """Fixed ASCII TSV v1/v2 schema; excludes identities, paths and source text.

    v2 is emitted only if ALL page records carry an explicit report schema.
    A partial/failed page gets blank report cells and a HOLD status.
    """
    if not isinstance(rows, list) or not 1 <= len(rows) <= 100:
        raise ValueError("EMPTY_BATCH_REPORT")
    with_report = any("R_SOURCE_YEAR" in row for row in rows)
    with_name = any("RECIPIENT_NAME_HEX" in row for row in rows)
    if with_name and not with_report:
        raise ValueError("NAME_REQUIRES_REPORT")
    with_edit = any("EDIT_SOURCE_YEAR" in row for row in rows)
    if with_edit and any(any(k not in row for k in EDIT_COLUMNS) for row in rows):
        raise ValueError("PARTIAL_EDIT_SCHEMA")
    with_filing = any("FILING_LIMIT" in row for row in rows)
    with_trial = any(any(k in row for k in FILING_TRIAL_COLUMNS) for row in rows)
    if with_trial and (not with_edit or not with_filing or
                       any(any(k not in row for k in FILING_TRIAL_COLUMNS)
                           for row in rows)):
        raise ValueError("PARTIAL_FILING_TRIAL_SCHEMA")
    if with_filing and (not with_name or
                        any("FILING_LIMIT" not in row for row in rows)):
        raise ValueError("FILING_REQUIRES_COMPLETE_NAMED_REPORT")
    if with_name and any("RECIPIENT_NAME_HEX" not in row for row in rows):
        raise ValueError("PARTIAL_NAME_SCHEMA")
    columns = (COLUMNS + (REPORT_COLUMNS if with_report else ())
               + (NAME_COLUMNS if with_name else ())
               + (FILING_COLUMNS if with_filing else ())
               + (EDIT_COLUMNS if with_edit else ())
               + (FILING_TRIAL_COLUMNS if with_trial else ()))
    if with_report and any(any(k not in row for k in REPORT_COLUMNS)
                           for row in rows):
        raise ValueError("PARTIAL_REPORT_SCHEMA")
    # Validate and serialize ALL rows before touching the destination.
    # A malformed later taxpayer must never leave an apparently valid prefix.
    with io.StringIO() as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for idx, row in enumerate(rows, 1):
            if type(row.get("PAGE")) is not int or row["PAGE"] != idx:
                raise ValueError("NON_CONTIGUOUS_SOURCE_PAGES")
            status = row.get("STATUS")
            if status not in ("HOLD", "PROVISIONAL"):
                raise ValueError("INVALID_BATCH_STATUS")
            _validate_batch_base(row)
            if row.get("REASON") in ("PDF_G20_COUNT_REVIEW", "PDF_COUNT_BOX_REVIEW") and status != "HOLD":
                raise ValueError("COUNT_DIAGNOSTIC_REQUIRES_HOLD")
            if row.get("REASON") == "PDF_SOURCE_TAX_REVIEW" and status != "HOLD":
                raise ValueError("SOURCE_TAX_DIAGNOSTIC_REQUIRES_HOLD")
            if status == "HOLD" and row.get("REFERENCE_LIMIT") not in ("", None):
                raise ValueError("HOLD_WITH_REFERENCE_LIMIT")
            if row.get("REASON") == "EDIT_SOURCE_YEAR_AFTER_TARGET" and (
                    status != "HOLD" or not with_edit or
                    any(type(row.get(k)) is not int
                        for k in ("EDIT_SOURCE_YEAR", "EDIT_TARGET_YEAR", "YEAR")) or
                    (row.get("EDIT_SOURCE_YEAR"), row.get("EDIT_TARGET_YEAR"), row.get("YEAR"))
                    != (2026, 2025, 2025) or
                    not year_order_diagnostic_warnings_clear(row.get("EDIT_WARNINGS"))):
                raise ValueError("INVALID_EDIT_YEAR_ORDER_DIAGNOSTIC")
            filing_only = row.get("REASON") == "EDIT_FIRST_YEAR_FILING_ONLY"
            if filing_only and (status != "PROVISIONAL" or not with_edit or
                    not with_filing or row.get("REFERENCE_LIMIT") not in ("", None) or
                    type(row.get("FILING_LIMIT")) is not int or
                    row.get("EDIT_MORTGAGE_OCCUPANCY_YEAR") != row.get("YEAR") or
                    row.get("EDIT_SOURCE_YEAR") != row.get("YEAR") or
                    row.get("EDIT_MORTGAGE_CLAIM_COUNT") != 1):
                raise ValueError("INVALID_FIRST_YEAR_FILING_ONLY")
            if with_report:
                trace = [row[k] for k in REPORT_COLUMNS]
                if status == "HOLD":
                    if any(value != "" for value in trace):
                        raise ValueError("HOLD_WITH_REPORT_NUMBERS")
                elif not all(type(value) is int for value in trace[:-1]):
                    raise ValueError("INVALID_REPORT_NUMBERS")
                elif trace[-1] not in ALLOWED_MODEL_LOCALITIES:
                    raise ValueError("INVALID_REPORT_LOCALITY")
                elif (trace[0] not in (2025, 2026)
                      or any(value < 0 or value > 10**12 for value in trace[:-1])
                      or trace[5] > 900000
                      or trace[6] != trace[4] // 5):
                    raise ValueError("INVALID_REPORT_TRACE")
                elif with_edit and (
                        type(row.get("EDIT_SOURCE_YEAR")) is not int
                        or type(row.get("EDIT_TARGET_YEAR")) is not int
                        or row["EDIT_SOURCE_YEAR"] != trace[0]
                        or row["EDIT_TARGET_YEAR"] != row["YEAR"]
                        or trace[0] > row["YEAR"]):
                    # Source-year evidence and target-year calculation must
                    # remain aligned when the full editor wire is present.
                    # Reject inconsistent output before publishing any rows.
                    raise ValueError("INVALID_REPORT_YEAR_BINDING")
            if with_name:
                encoded = row["RECIPIENT_NAME_HEX"]
                if encoded:
                    decode_name(encoded)
                elif encoded != "":
                    raise ValueError("INVALID_NAME_HEX")
            if with_filing:
                comparison = row["FILING_LIMIT"]
                if comparison not in (None, ""):
                    if (status != "PROVISIONAL" or
                        type(comparison) is not int or
                        comparison < 0 or
                        comparison > 10**9 or comparison % 1000):
                        raise ValueError("INVALID_FILING_COMPARISON")
                elif comparison not in ("", None):
                    raise ValueError("INVALID_FILING_COMPARISON")
                if (comparison not in ("", None) and
                        not filing_only and not isinstance(row.get("REFERENCE_LIMIT"), int)):
                    raise ValueError("FILING_WITHOUT_ONE_STOP")
            if with_trial:
                chosen = row["FILING_TRIAL_DONATION"]
                burden = row["FILING_TRIAL_BURDEN"]
                if (chosen in ("", None)) != (burden in ("", None)):
                    raise ValueError("INCOMPLETE_FILING_TRIAL_VALUES")
                if chosen not in ("", None) and (
                        status != "PROVISIONAL" or type(chosen) is not int or
                        type(burden) is not int or chosen < 2000 or
                        chosen > 10**9 or chosen % 1000 or
                        not 0 <= burden <= chosen or
                        (not filing_only and not isinstance(row.get("REFERENCE_LIMIT"), int))):
                    raise ValueError("INVALID_FILING_TRIAL_VALUES")
                if status == "HOLD" and chosen not in ("", None):
                    raise ValueError("HOLD_WITH_FILING_TRIAL_VALUES")
            if with_edit:
                if not with_filing:
                    raise ValueError("EDIT_REQUIRES_FILING")
                for key in EDIT_COLUMNS:
                    value = row[key]
                    if key in ("EDIT_MUNI_CLASS", "EDIT_FORMAT", "EDIT_WARNINGS"):
                        if (type(value) is not str or len(value) > 250 or
                                any(c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_|"
                                    for c in value)):
                            raise ValueError("INVALID_EDIT_METADATA")
                    elif value not in ("", None) and (
                            type(value) is not int or not 0 <= value <= 10**12):
                        raise ValueError("INVALID_EDIT_NUMERIC")
            writer.writerow([row.get(key, "") for key in columns])
        serialized = handle.getvalue()
        if len(serialized.encode("ascii")) > 128000:
            raise ValueError("BATCH_REPORT_TOO_LARGE")
    # Replace in the same directory only after the complete bridge has passed
    # validation and a temporary file has been flushed to disk.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
                mode="w", encoding="ascii", newline="", dir=Path(output).parent,
                prefix=".furusato_batch_", suffix=".tmp", delete=False) as stream:
            temporary = Path(stream.name)
            stream.write(serialized)
            stream.flush()
            os.fsync(stream.fileno())
        if create_only:
            # Edit requests promise a fresh output. Decide at publication,
            # never with another exists() check. Keep ordinary import replace.
            if os.name == "nt":
                os.rename(temporary, output)  # Windows refuses existing targets.
            else:
                os.link(temporary, output)  # Same-directory link; no fallback.
        else:
            os.replace(temporary, output)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
