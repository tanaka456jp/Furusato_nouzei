"""Reconcile source-year deductions, then project *distinct* target-year amounts.

Public code contains no real tax-slip data. A prior year's ordinary-spouse,
under-16-family and insurance-premium conditions are model assumptions, not
proof of the next year's facts. Unsupported categories fail closed.
"""
from audit_salary_donation_limit import (BASIC, independent_nta_fifth_table_salary_income,
                                         independent_family_salary_adjustment)
from bulk_salary_only import _life_deductions


class MortgageDeductionError(ValueError):
    """The withholding-slip deductions cannot be reconstructed safely."""



# Reviewed ordinary family deduction amounts: income tax / resident tax /
# personal difference. NTA No.1180; municipality human-difference tables.
_FAMILY_RATES = {
    "dependent_general_count": (380_000, 330_000, 50_000),
    "dependent_special_count": (630_000, 450_000, 180_000),
    "dependent_elderly_count": (480_000, 380_000, 100_000),
    "dependent_cohabiting_elderly_count": (580_000, 450_000, 130_000),
}


def reviewed_family_details(fields, source_year, target_year):
    """Do not guess a dependent's age or source/target eligibility.

    A general dependent may be 16-18 OR 23+. Where the ordinary and
    enhanced combined R8 deductions differ, explicit 0/1 under-23
    confirmation is needed unless another reviewed dependent proves the
    age condition. Equal amounts do not establish eligibility.
    """
    counts = {}
    for key in _FAMILY_RATES:
        value = fields.get(key, 0)
        if type(value) is not int or not 0 <= value <= 30:
            raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
        counts[key] = value
    under16 = fields.get("under16_count", 0)
    if type(under16) is not int or not 0 <= under16 <= 30:
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    if under16 + sum(counts.values()) > 30:
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    flag = fields.get("under23_life_eligible_flag")
    if flag is not None and (type(flag) is not int or flag not in (0, 1)):
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    known = under16 > 0 or counts["dependent_special_count"] > 0
    if flag == 0 and known:
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    if flag == 1 and not (known or counts["dependent_general_count"] > 0):
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    if (flag is None and counts["dependent_general_count"] > 0
            and not known and fields.get("life_new", 0)
            and 2026 in (source_year, target_year)):
        # Unknown age matters only where the *combined* R8 national/local
        # deduction changes. Compare both already-supported outcomes; do
        # not assume eligibility, nor use a premium-size shortcut.
        try:
            ordinary = _life_deductions(fields, year=2026)
            enhanced = _life_deductions(fields, year=2026, eligible_under23=True)
        except (TypeError, ValueError):
            raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW") from None
        if ordinary != enhanced:
            raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    return {
        "national": sum(counts[k] * v[0] for k, v in _FAMILY_RATES.items()),
        "resident": sum(counts[k] * v[1] for k, v in _FAMILY_RATES.items()),
        "personal_difference": 50_000 + sum(
            counts[k] * v[2] for k, v in _FAMILY_RATES.items()),
        "family_count": under16 + sum(counts.values()),
        "has_eligible_under23": known or flag == 1,
        "has_adult_dependents": sum(counts.values()) > 0,
    }


def confirmed_life_deductions(fields, year, family):
    """Use the source-year rule, without treating missing ages as ineligible.

    The old and enhanced amounts may be numerically identical (e.g. a small
    new premium alone). Only a material difference needs additional evidence.
    """
    ordinary = _life_deductions(fields, year=year)
    if year != 2026:
        return ordinary
    enhanced = _life_deductions(fields, year=year, eligible_under23=True)
    if family["has_eligible_under23"]:
        return enhanced
    if ordinary == enhanced or fields.get("under23_life_eligible_flag") == 0:
        return ordinary
    # All five source counts must actually be present to infer there are no
    # potential under-23 dependents; an unrestricted general dependent may
    # be age 16–18. Disputed flags/counts are rejected in reviewed_family_details.
    if (all(key in fields for key in (*_FAMILY_RATES, "under16_count"))
            and fields["dependent_general_count"] == 0):
        return ordinary
    raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")


def reviewed_positive_salary_adjustment(fields, source_year, target_year):
    """Narrow same-year salary-only reference; not proof of a real family.

    Accept a positive G47 only for an explicit under-16 or ordinary special
    dependent count, with exact G05 and statutory amount. No inference from
    G47 alone, from the separate life-insurance flag, or from a prior year.
    Housing, special disability, pension or special-relative routes remain
    out of this bounded scenario. Keep all ordinary deduction reconciliations.
    """
    reason = "SALARY_ADJUSTMENT_FAMILY_REVIEW"
    if (type(source_year) is not int or type(target_year) is not int
            or source_year not in (2025, 2026) or target_year != source_year
            or type(fields) is not dict):
        raise MortgageDeductionError(reason)
    gross, adjustment, salary = (fields.get(k) for k in
                                 ("salary_gross", "income_adjustment", "salary_reference"))
    if (type(gross) is not int or not 8_500_000 < gross <= 20_000_000
            or type(adjustment) is not int or adjustment <= 0
            or type(salary) is not int):
        raise MortgageDeductionError(reason)
    # The narrow family scenario does not establish these separate reliefs.
    for key in ("mortgage_credit", "mortgage_possible_credit",
                "mortgage_occupancy_year", "mortgage_claim_count",
                "spouse_deduction_reference", "spouse_income_reference",
                "spouse_eligibility_flag", "special_relative_count",
                "special_relative_deduction_reference"):
        if key in fields and (type(fields[key]) is not int or fields[key] != 0):
            raise MortgageDeductionError(reason)
    family = reviewed_family_details(fields, source_year, target_year)
    age_evidence = (fields.get("under16_count", 0) > 0 or
                    fields.get("dependent_special_count", 0) > 0)
    if not age_evidence or not family["has_eligible_under23"]:
        raise MortgageDeductionError(reason)
    expected = independent_family_salary_adjustment(
        source_year, gross, has_eligible_under23=True,
        verified_special_disability=None)
    if adjustment != expected or salary != (
            independent_nta_fifth_table_salary_income(source_year, gross) - expected):
        raise MortgageDeductionError(reason)
    return adjustment


def reconcile_mortgage_deductions(fields, source_year, target_year,
                                  source_basic, source_salary, target_salary):
    if source_year not in (2025, 2026) or target_year not in (2025, 2026):
        raise MortgageDeductionError("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
    if not isinstance(fields, dict):
        raise MortgageDeductionError("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
    if any(type(fields.get(k)) is not int for k in
           ("social_insurance", "deductions_reference")):
        raise MortgageDeductionError("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
    if any(type(v) is not int or v < 0 for v in
           (source_basic, source_salary, target_salary)):
        raise MortgageDeductionError("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
    source_basic_expected = next(
        (amount for ceiling, amount in BASIC[source_year]
         if source_salary <= ceiling), None)
    target_basic = next(
        (amount for ceiling, amount in BASIC[target_year]
         if target_salary <= ceiling), None)
    if source_basic != source_basic_expected or target_basic is None:
        raise MortgageDeductionError("MORTGAGE_BASIC_DEDUCTION_REVIEW")

    children = fields.get("under16_count", 0)
    if type(children) is not int or not 0 <= children <= 30:
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")
    # Entered family counts remain a next-year projection assumption.
    family = reviewed_family_details(fields, source_year, target_year)
    target_under23 = target_year == 2026 and family["has_eligible_under23"]
    try:
        source_life, _ = confirmed_life_deductions(fields, source_year, family)
        target_life, target_resident_life = confirmed_life_deductions(fields, target_year, family)
    except MortgageDeductionError:
        raise
    except (ValueError, TypeError):
        raise MortgageDeductionError("MORTGAGE_LIFE_PREMIUM_REVIEW") from None
    source_life_reference = fields.get("life_deduction_reference", 0)
    if type(source_life_reference) is not int or source_life_reference != source_life:
        raise MortgageDeductionError("MORTGAGE_LIFE_PREMIUM_REVIEW")

    quake = fields.get("earthquake_deduction_reference", 0)
    old_long = fields.get("old_long_premium_reference", 0)
    if (type(quake) is not int or not 0 <= quake <= 50_000
            or type(old_long) is not int or old_long < 0):
        raise MortgageDeductionError("MORTGAGE_EARTHQUAKE_REVIEW")
    if old_long:
        # G28 alone cannot allocate mixed ordinary/old-long relief.
        raise MortgageDeductionError("MORTGAGE_EARTHQUAKE_REVIEW")
    # With no old-long premium, G28<50k equals ordinary earthquake premium.
    # The resident-tax deduction is half, rounded up, capped at 25k.
    resident_quake = min((quake + 1) // 2, 25_000)

    source_spouse = 0
    resident_spouse = 0
    spouse_inferred = False
    spouse_amount = fields.get("spouse_deduction_reference")
    spouse_income = fields.get("spouse_income_reference")
    # A positive G09 with both detail boxes absent is not evidence for a
    # zero spouse deduction. Nor is any non-binary value an eligibility flag.
    # Keep the existing, narrower G09/G43/G06 inference when G43 is present.
    flag = fields.get("spouse_eligibility_flag", 0)
    if (type(flag) is not int or flag not in (0, 1) or
            (flag == 1 and spouse_amount is None and spouse_income is None)):
        raise MortgageDeductionError("MORTGAGE_SPOUSE_DEDUCTION_REVIEW")
    # Batch editor faithfully stores explicit zeros for empty source boxes.
    # (deduction=0, income=0, eligibility=0) means NO spouse deduction,
    # not an invalid claim to a 380,000-yen ordinary-spouse deduction.
    if (spouse_amount == 0 and spouse_income in (None, 0)
            and fields.get("spouse_eligibility_flag", 0) == 0):
        spouse_amount = None
        spouse_income = None
    if spouse_amount is None and type(spouse_income) is int:
        # Some native PDFs print G13 immediately *after* its amount, so a
        # strict right-of-anchor extractor can omit it. Infer the 380k
        # ordinary-spouse relief ONLY when G09 confirms spouse presence,
        # G43 confirms low spouse income and the entire remaining G06
        # difference is exactly 380k. It is still a source assumption.
        residual = (fields["deductions_reference"] - fields["social_insurance"]
                    - source_basic - source_life - quake)
        if fields.get("spouse_eligibility_flag") == 1 and residual == 380_000:
            spouse_amount = residual
            spouse_inferred = True
    if spouse_amount is not None or spouse_income is not None:
        # G13=380k and G43<=income threshold establish an ordinary spouse
        # only in the first income band. Do not silently infer elderly spouse,
        # special-spouse, or other unreported family conditions.
        source_limit = 580_000 if source_year == 2025 else 620_000
        if (type(spouse_amount) is not int
                or type(spouse_income) is not int
                or spouse_amount != 380_000
                or not 0 <= spouse_income <= source_limit
                or source_salary > 9_000_000
                or target_salary > 9_000_000):
            raise MortgageDeductionError("MORTGAGE_SPOUSE_DEDUCTION_REVIEW")
        source_spouse, resident_spouse = 380_000, 330_000

    # Positive salary adjustment changes salary income, not G06 deductions.
    # Only the separately reviewed family scenario may proceed.
    if fields.get("income_adjustment", 0) != 0:
        reviewed_positive_salary_adjustment(fields, source_year, target_year)
        if source_salary != fields["salary_reference"] or target_salary != source_salary:
            raise MortgageDeductionError("SALARY_ADJUSTMENT_FAMILY_REVIEW")
    if any(fields.get(k, 0) not in (0, None) for k in
           ("special_relative_count", "special_relative_deduction_reference")):
        raise MortgageDeductionError("MORTGAGE_FAMILY_DEDUCTION_REVIEW")

    social = fields["social_insurance"]
    source_national = (social + source_basic + source_life + quake
                       + source_spouse + family["national"])
    if fields["deductions_reference"] != source_national:
        raise MortgageDeductionError("MORTGAGE_DEDUCTION_DETAIL_REVIEW")

    return {
        "source_national": source_national,
        "target_basic": target_basic,
        "target_national": (social + target_basic + target_life + quake
                            + source_spouse + family["national"]),
        "target_resident": (social + 430_000 + target_resident_life
                            + resident_quake + resident_spouse + family["resident"]),
        "personal_difference": (family["personal_difference"]
                                + (50_000 if source_spouse else 0)),
        "family_count": family["family_count"] + (1 if source_spouse else 0),
        "prior_year_adult_dependents_assumed": (
            target_year != source_year and family["has_adult_dependents"]),
        "prior_year_under23_life_assumed": (
            target_year != source_year and target_under23),
        "prior_year_spouse_assumed": (
            target_year != source_year and source_spouse > 0),
        "source_spouse_inferred_from_total": spouse_inferred,
        "mortgage_possible_unchanged": target_year != source_year,
    }
