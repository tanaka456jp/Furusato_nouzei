"""Synthetic-only independent salary tax-return donation ceiling (no housing).

Computes national income tax change, reconstruction surtax, and local basic
and special credits at each candidate donation. No person's true eligibility
is inferred. Sources: NTA No.1155 and Kyoto City donation tax-credit rules.
"""
from fractions import Fraction
from audit_salary_donation_limit import independent_salary_ceiling
from audit_withholding_reconciliation import progressive_income_tax


def calculate_salary_filing_case(*, year, salary_income, national_deductions,
                                 resident_deductions, donation,
                                 municipality="standard",
                                 personal_difference=50_000):
    if type(year) is not int or year not in (2025, 2026):
        raise ValueError("UNAPPROVED_FILING_YEAR")
    if any(type(v) is not int or v < 0 or v > 10**12 for v in
           (salary_income, national_deductions, resident_deductions,
            donation, personal_difference)):
        raise ValueError("INVALID_FILING_INPUT")
    if (salary_income <= 450_000 or national_deductions >= salary_income
            or resident_deductions >= salary_income or
            not 2_000 <= donation <= salary_income * 3 // 10):
        raise ValueError("FILING_OUTSIDE_SUPPORTED_SCOPE")
    base = independent_salary_ceiling(
        year=year, salary_income=salary_income,
        resident_deductions=resident_deductions,
        personal_difference=personal_difference, municipality=municipality)
    national_before = (salary_income - national_deductions) // 1000 * 1000
    deductible = min(donation, salary_income * 4 // 10) - 2_000
    national_after = max(
        0, salary_income - national_deductions - deductible) // 1000 * 1000
    tax_before = progressive_income_tax(national_before)
    tax_after = progressive_income_tax(national_after)
    # Income-tax return uses exact-yen amounts, not withholding's 100-yen floor.
    national_saving = tax_before * 1021 // 1000 - tax_after * 1021 // 1000
    local_base = min(donation, salary_income * 3 // 10) - 2_000
    resident_saving = min(
        base["resident_income_levy"],
        local_base // 10 + min(base["resident_income_levy"] // 5,
                              int(Fraction(local_base) * base["special_ratio"])))
    total = national_saving + resident_saving
    return {"scope": "SYNTHETIC_ONLY", "donation_limit": "NOT_VERIFIED",
            "national_tax_saving": national_saving,
            "resident_tax_saving": resident_saving,
            "total_saving": total,
            "within_2000_yen_reference": total + 1 >= donation - 2_000}


def independent_salary_filing_ceiling(*, year, salary_income,
                                     national_deductions, resident_deductions,
                                     municipality="standard",
                                     personal_difference=50_000):
    """Conservative safe prefix on a ¥1,000 grid; no monotonicity assumption."""
    ceiling = 0
    for donation in range(2_000, salary_income * 3 // 10 + 1, 1_000):
        case = calculate_salary_filing_case(
            year=year, salary_income=salary_income,
            national_deductions=national_deductions,
            resident_deductions=resident_deductions, donation=donation,
            municipality=municipality,
            personal_difference=personal_difference)
        if not case["within_2000_yen_reference"]:
            break
        ceiling = donation
    return {"scope": "SYNTHETIC_ONLY", "donation_limit": "NOT_VERIFIED",
            "tax_return_thousand_yen_reference": ceiling,
            "stop_on_first_failure": True}


def zero_national_salary_filing_reference(*, year, salary_income, basic, social,
                                          municipality):
    """Conservative R8 salary-only final-return comparison (never one-stop).

    Only basic + verified social deductions, no household deduction or
    other income/credits. The caller separately reconciles the source.
    This is a 1,000-yen-grid *conditional reference*, not a certified cap.
    NTA 1155/2662; Kyoto City pages 54663, 28147 and 28121.
    """
    if (type(year) is not int or year != 2026
            or any(type(v) is not int for v in (salary_income, basic, social))
            or not 1_350_000 < salary_income <= 4_890_000 or basic != 1_040_000
            or not 0 <= social <= salary_income
            or municipality not in ("standard", "designated")):
        raise ValueError("ZERO_NATIONAL_FILING_OUTSIDE_SCOPE")
    # Strictly negative difference, not a zero withholding entry or
    # the year-end 100-yen rounding case. There is no national tax saving.
    if salary_income >= basic + social:
        raise ValueError("ZERO_NATIONAL_FILING_NOT_ESTABLISHED")
    model = independent_salary_ceiling(
        year=year, salary_income=salary_income, resident_deductions=430_000+social,
        personal_difference=50_000, municipality=municipality)
    if model["special_ratio"] != Fraction(9, 10):
        raise ValueError("ZERO_NATIONAL_FILING_RATE_NOT_ESTABLISHED")
    # For each city/prefecture share separately, (D-2000)*9*s/100
    # must fit the post-adjustment 20% cap. Even if a pooled cap
    # fits in these grid examples, never infer the split from its sum.
    # The 100-yen truncated levies give conservative, not inflated, caps.
    shares = (6, 4) if municipality == "standard" else (8, 2)
    upper = salary_income * 3 // 10
    for levy, share in zip(model["resident_income_levy_parts"], shares):
        upper = min(upper, 2_000 + levy * 20 // (9 * share),
                    2_000 + levy * 10 // share)
    ref = upper // 1_000 * 1_000
    if ref <= 2_000:
        raise ValueError("NO_MEANINGFUL_ZERO_NATIONAL_FILING_REFERENCE")
    return ref
