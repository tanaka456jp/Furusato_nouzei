"""Automatic *hypothetical* amount from one withholding slip, no user attestation.

Never converts a source slip to a VERIFIED contribution ceiling. This estimate
assumes one salary only, no independent income, unchanged annual employment
conditions, source national non-basic deductions carried unchanged, resident
basic deduction of JPY 430,000, and no resident-tax/filing tax credits.
For a preceding-year slip, the target tax year's salary table and national
basic are applied, but no future employment/family fact is asserted.
"""
from audit_salary_donation_limit import (
    BASIC, independent_nta_fifth_table_salary_income, independent_salary_ceiling,
    resident_income_levy_exemption_limit,
)
from bulk_salary_only import earthquake_payment_requires_review, source_warning_codes
from batch_source_deductions import (MortgageDeductionError, reconcile_mortgage_deductions,
                                     reviewed_positive_salary_adjustment)

REQUIRED = ("salary_gross", "salary_reference", "deductions_reference",
            "social_insurance", "income_tax_withheld")
FATAL_WARNINGS = ("INVALID_", "CONFLICT_", "AMBIGUOUS_", "UNSUPPORTED_",
                  "UNVERIFIED_", "OCR_REQUIRES_VERIFICATION", "YEAR_NOT_APPROVED")


def _plain_zero_national_source(extracted, fields, source_year, target_year, confirmations):
    # Only an explicit structured comparison can use the extra reference.
    # PDF blank/fused fields can look like a literal zero after extraction.
    # The companion confirmations are supplied by a caller that has separately
    # reviewed the stated facts; they are never loaded from a PDF or inferred.
    needed = {"salary_only_no_pension_or_other_income",
              "no_other_credits_or_personal_reliefs", "no_dependents_or_spouse_relief",
              "under16_count_zero_checked", "salary_adjustment_zero_checked",
              "basic_and_social_only_checked"}
    if (extracted.get("format") not in ("STRUCTURED_JSON", "STRUCTURED_TEXT")
            or extracted.get("schema") != "furusato-withholding-extract/v1"
            or extracted.get("status") != "READY_FOR_EXCEL_CROSSCHECK"
            or extracted.get("warnings") != [] or type(confirmations) is not dict
            or confirmations.keys() != needed
            or any(value is not True for value in confirmations.values())):
        return False
    # Scope admission only. Unknown/present special fields do not prove
    # ordinary eligibility; an unobserved under-16 count is not zero.
    # Keep the result conditional on the existing salary/residence assumptions.
    required = set(REQUIRED) | {"basic_reference", "under16_count", "income_adjustment"}
    ordinary_zero = {"dependent_general_count", "dependent_special_count",
                     "dependent_elderly_count", "dependent_cohabiting_elderly_count",
                     "special_relative_count", "special_relative_deduction_reference",
                     "spouse_eligibility_flag", "spouse_deduction_reference",
                     "under23_life_eligible_flag", "life_deduction_reference",
                     "life_new", "life_old", "medical_care", "annuity_new", "annuity_old",
                     "earthquake_deduction_reference", "old_long_premium_reference",
                     "income_adjustment"}
    if not (source_year == target_year == 2026 and required <= fields.keys()
            and fields.keys() <= required | ordinary_zero
            and all(type(v) is int for v in fields.values())
            and fields["income_tax_withheld"] == fields["under16_count"] == 0
            and fields["deductions_reference"] == fields["basic_reference"] + fields["social_insurance"]
            and all(fields[k] == 0 for k in fields.keys() & ordinary_zero)):
        return False
    return True


def make_automatic_reference(extracted, target_year, filing_trial_donation=None, *,
                             structured_zero_filing_checks=None):
    """Return only a safe numeric hypothetical or a no-number HOLD code."""
    def hold(reason):
        return {"status": "HOLD", "reason": reason}
    if not isinstance(extracted, dict):
        return hold("DOCUMENT_UNRELIABLE")
    if type(target_year) is not int or target_year not in BASIC:
        return hold("TARGET_YEAR_UNAPPROVED")
    source_year = extracted.get("year")
    if type(source_year) is not int or source_year not in BASIC:
        return hold("SOURCE_YEAR_UNAPPROVED")
    if source_year > target_year or target_year - source_year > 1:
        return hold("SOURCE_TARGET_UNAPPROVED")
    fields = extracted.get("fields") or {}
    if not isinstance(fields, dict):
        return hold("FIELDS_MISSING")
    if any(key not in fields or type(fields[key]) is not int
           for key in REQUIRED):
        return hold("REQUIRED_FIELDS_MISSING")
    warnings = source_warning_codes(extracted.get("warnings"))
    if warnings is None:
        return hold("WARNINGS_INVALID")
    fatal = {w for w in warnings if w.startswith(FATAL_WARNINGS)}
    if fatal == {"UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW"}:
        return hold("SOURCE_TAX_NOT_RECONCILED")
    if fatal:
        return hold("DOCUMENT_UNRELIABLE")
    if extracted.get("format") not in (
            "PDF_TEXT", "PDF_PAGE_SELECTED", "STRUCTURED_JSON",
            "STRUCTURED_TEXT", "TEXT_LABELS"):
        return hold("OCR_OR_UNSUPPORTED_SOURCE")
    hint = extracted.get("municipality_hint")
    if hint is not None and (not isinstance(hint, dict)
                            or ("class" in hint and type(hint["class"]) is not str)):
        return hold("DOCUMENT_UNRELIABLE")
    hint = hint or {}
    gross = fields["salary_gross"]
    gross_source_income = fields["salary_reference"]
    gross_deductions = fields["deductions_reference"]
    social = fields["social_insurance"]
    if (not 0 <= gross <= 20_000_000
            or not 0 <= gross_source_income <= gross
            or not 0 <= gross_deductions <= 10**12
            or not 0 <= social <= gross_deductions
            or not 0 <= fields["income_tax_withheld"] <= gross):
        return hold("INVALID_INCOME_OR_DEDUCTIONS")
    # For ordinary salary at/below 8.5m there is no year-end family
    # salary adjustment. A zero (or even matching positive) withholding
    # total cannot validate G05; use the original slip's statutory table,
    # not the donation year's table or a value inferred from deductions.
    # Other regimes, such as an early R8 settlement, require manual review.
    if gross <= 8_500_000 and (
            gross_source_income != independent_nta_fifth_table_salary_income(source_year, gross)
            or type(fields.get("income_adjustment", 0)) is not int
            or fields.get("income_adjustment", 0) != 0):
        return hold("SALARY_REFERENCE_NOT_RECONCILED")
    if gross > 8_500_000:
        # No family fact is inferred. An ordinary year-end salary slip can
        # record no adjustment or the entire statutory amount (rounded UP
        # to one yen), NEVER an arbitrary portion below the 150k maximum.
        # A pension adjustment is a different final-return calculation.
        source_adjustment = fields.get("income_adjustment", 0)
        full_adjustment = (min(gross, 10_000_000) - 8_500_000 + 9) // 10
        if (type(source_adjustment) is not int
                or source_adjustment not in (0, full_adjustment)
                or gross_source_income !=
                    independent_nta_fifth_table_salary_income(source_year, gross) - source_adjustment):
            return hold("SALARY_REFERENCE_NOT_RECONCILED")
    if fields.get("income_adjustment", 0):
        # Native PDF family marks and their eligibility are not independently
        # established by G47. Do not relax existing PDF warnings or infer
        # disability, pension income, or prior-year family conditions.
        if (extracted.get("warnings") != [] or
                (extracted.get("format") not in ("STRUCTURED_JSON", "STRUCTURED_TEXT")
                 and extracted.get("manual_edit_scenario") is not True)):
            return hold("SALARY_ADJUSTMENT_FAMILY_REVIEW")
        try:
            reviewed_positive_salary_adjustment(fields, source_year, target_year)
        except (MortgageDeductionError, ValueError, TypeError, KeyError):
            return hold("SALARY_ADJUSTMENT_FAMILY_REVIEW")
    # G46 is national, and belongs to the slip's year, not the donation year.
    # G05 is only a proxy for total income within this salary-only hypothesis.
    expected_basic = next((v for upper, v in BASIC[source_year]
                           if gross_source_income <= upper), None)
    if expected_basic is None:
        return hold("BASIC_DEDUCTION_UNKNOWN")
    if ("basic_reference" not in fields and extracted["format"] not in
            ("STRUCTURED_JSON", "STRUCTURED_TEXT")):
        # A missing extraction is not an assertion that the source omitted G46.
        # Native/label readers can lose an explicit zero or unreadable amount.
        return hold("MORTGAGE_BASIC_DEDUCTION_REVIEW")
    source_basic = fields.get("basic_reference", expected_basic)
    if type(source_basic) is not int or source_basic != expected_basic:
        # Reuse the bridge's existing localized basic-deduction review reason.
        # Other income, residence or pre-reform treatment can legitimately differ.
        return hold("MORTGAGE_BASIC_DEDUCTION_REVIEW")
    nonbasic = gross_deductions - source_basic
    if nonbasic < social:
        return hold("SOURCE_DEDUCTIONS_INCONSISTENT")
    mortgage_keys = ("mortgage_credit", "mortgage_possible_credit",
                     "mortgage_occupancy_year", "mortgage_claim_count")
    if any(k in fields and type(fields[k]) is not int for k in mortgage_keys):
        return hold("MORTGAGE_OCCUPANCY_CLASS_REVIEW")
    mortgage_present = any(fields.get(k) not in (None, 0) for k in mortgage_keys)
    # An explicitly mismatching source-year tax is evidence for review,
    # not grounds to return a source-based number. Zero remains valid when
    # it reconciles. Housing keeps its existing specialized review path.
    if not mortgage_present:
        from audit_withholding_reconciliation import reconcile
        if reconcile(source_year, fields)["source_tax"] != "MATCH":
            return hold("SOURCE_TAX_NOT_RECONCILED")
    # Source-year deductions are reconciled after salary projection so the
    # target-year basic/insurance rules cannot contaminate the source check.
    mortgage_deductions = None
    model = None
    model_locality = "UNCERTAIN"
    try:
        # Even when estimating a future year, keep source income-adjustment
        # as an explicit hypothesis and do not claim it was re-verified.
        adjustment = fields.get("income_adjustment", 0)
        if type(adjustment) is not int or adjustment < 0 or adjustment > 150_000:
            return hold("SALARY_ADJUSTMENT_UNSUPPORTED")
        projected_salary = (gross_source_income if target_year == source_year
                            else independent_nta_fifth_table_salary_income(
                                target_year, gross) - adjustment)
        if projected_salary < 0 or projected_salary > gross:
            return hold("PROJECTED_SALARY_INVALID")
        if earthquake_payment_requires_review(fields):
            return hold("MORTGAGE_EARTHQUAKE_REVIEW")
        # Both dates matter: the statutory salary deduction can move the
        # same gross wage across the 450k threshold in the projected year.
        # A presumptive local exemption cannot validate other source amounts.
        blank_g26_low = ("BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW" in warnings
                         and min(gross_source_income, projected_salary) <= 450_000)
        if blank_g26_low and social != 0:
            return hold("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
        if (blank_g26_low and "life_deduction_reference" in fields
                and type(fields["life_deduction_reference"]) is not int):
            return hold("MORTGAGE_LIFE_PREMIUM_REVIEW")
        # A verified family count requires recomputation of LOCAL deductions,
        # never the source national nonbasic amount carried into local tax.
        # A printed G27, G45, G72 or G74 is evidence even if all other
        # detailed fields are blank. Never let an unsupported claim take
        # the no-detail shortcut. Only an absent field or a strict integer
        # zero is neutral; False/0.0/null are not original numeric values.
        detail_checks = (
            ("life_deduction_reference", "MORTGAGE_LIFE_PREMIUM_REVIEW"),
            ("old_long_premium_reference", "MORTGAGE_EARTHQUAKE_REVIEW"),
            ("special_relative_count", "MORTGAGE_FAMILY_DEDUCTION_REVIEW"),
            ("special_relative_deduction_reference", "MORTGAGE_FAMILY_DEDUCTION_REVIEW"),
            # Zero-like invalid values (False, None, 0.0, empty text) must not
            # bypass the detailed reconciliation through a truthiness test.
            *((k, "MORTGAGE_FAMILY_DEDUCTION_REVIEW") for k in (
                "under16_count", "dependent_general_count", "dependent_special_count",
                "dependent_elderly_count", "dependent_cohabiting_elderly_count",
                "under23_life_eligible_flag")),
            *((k, "MORTGAGE_SPOUSE_DEDUCTION_REVIEW") for k in (
                "spouse_deduction_reference", "spouse_income_reference", "spouse_eligibility_flag")),
            *((k, "MORTGAGE_LIFE_PREMIUM_REVIEW") for k in (
                "life_new", "life_old", "medical_care", "annuity_new", "annuity_old")),
            ("earthquake_deduction_reference", "MORTGAGE_EARTHQUAKE_REVIEW"),
        )
        for key, reason in detail_checks:
            if key in fields and type(fields[key]) is not int:
                return hold(reason)
        printed_detail = any(fields.get(key, 0) != 0 for key, _ in detail_checks)
        family_details_entered = printed_detail or any(fields.get(k, 0) for k in (
            "under16_count", "dependent_general_count", "dependent_special_count",
            "dependent_elderly_count", "dependent_cohabiting_elderly_count",
            "under23_life_eligible_flag",
            "spouse_deduction_reference", "spouse_income_reference",
            "spouse_eligibility_flag", "life_new", "life_old",
            "medical_care", "annuity_new", "annuity_old",
            "earthquake_deduction_reference"))
        if mortgage_present or family_details_entered or blank_g26_low or adjustment:
            try:
                mortgage_deductions = reconcile_mortgage_deductions(
                    fields, source_year, target_year, source_basic,
                    gross_source_income, projected_salary)
            except MortgageDeductionError as exc:
                return hold(str(exc))
        elif source_year == target_year == 2026 and nonbasic != social:
            # A matched source withholding (G08), even zero, proves only
            # arithmetic against G06. With no reviewed deduction detail,
            # do not copy its unexplained surplus to resident-tax relief.
            # No personal/family category is inferred from a residual.
            return hold("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
        resident_deductions = (mortgage_deductions["target_resident"]
                               if mortgage_deductions is not None
                               else nonbasic + 430_000)
        personal_difference = (mortgage_deductions["personal_difference"]
                               if mortgage_deductions is not None else 50_000)
        if (projected_salary <= 450_000 or
                (mortgage_deductions is not None and
                 projected_salary <= resident_income_levy_exemption_limit(
                     mortgage_deductions["family_count"]))):
            # Confirmed family count can raise the resident income-levy
            # exemption above the universal single-taxpayer threshold.
            # The taxable base alone must never generate a false cap.
            amount = 0
        elif resident_deductions >= projected_salary:
            amount = 0
        else:
            # Use only the source recipient's G01 municipality *candidate*
            # as a model assumption, never as January 1 residency proof.
            category = hint.get("class")
            if category == "STANDARD":
                places = ("standard",)
                model_locality = "STANDARD"
            elif category == "DESIGNATED":
                places = ("designated",)
                model_locality = "DESIGNATED"
            else:
                # Unknown / special ordinance: choose the smaller ordinary
                # scenario only; the actual statute may differ materially.
                places = ("standard", "designated")
            scenarios = [independent_salary_ceiling(
                year=target_year, salary_income=projected_salary,
                resident_deductions=resident_deductions,
                personal_difference=personal_difference, municipality=place,
            ) for place in places]
            # Keep the exact *chosen* model with the minimum reference.
            # Never mix the rate from one municipality with the levy of another.
            model = min(scenarios, key=lambda x: x["thousand_yen_reference"])
            amount = model["thousand_yen_reference"]
    except (TypeError, ValueError, KeyError):
        return hold("MODEL_OUTSIDE_SCOPE")
    # Default batch route is NO tax return + one-stop application. A
    # housing-credit slip must never silently receive the no-credit amount.
    filing_higher = None
    filing_limit = None
    first_year_filing_only = False
    filing_trial_amount = None
    filing_trial_burden = None
    zero_filing_evidence_missing = False
    if not mortgage_present and model is not None:
        # Compute the tax-return pathway independently, not by copying I.
        # A source-year income-tax match and reconciled target-year resident
        # deductions are required; otherwise only filing stays unconfirmed.
        from audit_withholding_reconciliation import reconcile
        from audit_salary_filing import independent_salary_filing_ceiling
        try:
            projected = (mortgage_deductions
                         if mortgage_deductions is not None
                         else reconcile_mortgage_deductions(
                             fields, source_year, target_year, source_basic,
                             gross_source_income, projected_salary))
            if (reconcile(source_year, fields).get("source_tax") == "MATCH"
                    and projected["target_resident"] == resident_deductions
                    and hint.get("class")
                    in ("STANDARD", "DESIGNATED")):
                if projected["target_national"] >= projected_salary:
                    if not _plain_zero_national_source(extracted, fields, source_year, target_year,
                                                       structured_zero_filing_checks):
                        zero_filing_evidence_missing = True
                        raise ValueError("ZERO_NATIONAL_FILING_SOURCE_UNCONFIRMED")
                    from audit_salary_filing import zero_national_salary_filing_reference
                    filing_limit = zero_national_salary_filing_reference(
                        year=target_year, salary_income=projected_salary, basic=source_basic,
                        social=social, municipality=places[0])
                else:
                    filing_limit = independent_salary_filing_ceiling(
                        year=target_year, salary_income=projected_salary,
                        national_deductions=projected["target_national"],
                        resident_deductions=projected["target_resident"],
                        municipality=places[0],
                        personal_difference=projected["personal_difference"]
                    )["tax_return_thousand_yen_reference"]
                if filing_limit > amount:
                    filing_higher = filing_limit
        except (MortgageDeductionError, ValueError, TypeError, KeyError):
            filing_limit = None
    if mortgage_present:
        from batch_mortgage_one_stop import (
            MortgageBatchScopeError, compare_mortgage_modes)
        if model is None:
            return hold("MORTGAGE_NO_RESIDENT_TAX_CAP")
        try:
            comparison = compare_mortgage_modes(
                evidence=extracted, source_year=source_year,
                target_year=target_year, salary_income=projected_salary,
                national_deductions=mortgage_deductions["target_national"],
                resident_deductions=resident_deductions,
                national_basic=mortgage_deductions["target_basic"],
                municipality_class=hint.get("class", "UNCERTAIN"),
                trial_donation=filing_trial_donation)
        except MortgageBatchScopeError as exc:
            # Only immutable, reviewed reason codes can travel to the Excel
            # bridge; never carry document text or personal identifiers.
            distinctions = {
                # Preserve the original printed withholding contradiction;
                # the editor must not silently replace it by a modeled tax.
                "MORTGAGE_SOURCE_TAX_NOT_RECONCILED": "SOURCE_TAX_NOT_RECONCILED",
                "MORTGAGE_POSSIBLE_CREDIT_REQUIRED":
                    "MORTGAGE_POSSIBLE_AMOUNT_MISSING",
                "MORTGAGE_OCCUPANCY_OR_CLASS_UNVERIFIED":
                    "MORTGAGE_OCCUPANCY_CLASS_REVIEW",
                "MORTGAGE_NEXT_YEAR_NOT_VERIFIED":
                    "MORTGAGE_NEXT_YEAR_REVIEW",
                "MORTGAGE_MUNICIPALITY_RATE_UNVERIFIED":
                    "MORTGAGE_LOCAL_TAX_REVIEW",
                "MORTGAGE_FIRST_YEAR_FILING_REVIEW": "MORTGAGE_FIRST_YEAR_FILING_REVIEW",
            }
            return hold(distinctions.get(
                str(exc), "MORTGAGE_ONE_STOP_REQUIRES_INDIVIDUAL_REVIEW"))
        except (TypeError, ValueError):
            return hold("MORTGAGE_ONE_STOP_REQUIRES_INDIVIDUAL_REVIEW")
        amount = comparison["one_stop_limit"]
        first_year_filing_only = comparison["first_year_filing_only"]
        filing_higher = comparison["filing_higher_limit"]
        filing_limit = comparison["filing_limit"]
        filing_trial_amount = comparison.get("filing_trial_donation")
        filing_trial_burden = comparison.get("filing_trial_burden")
        # The independent minimum after housing must use the corresponding
        # locality's *same* levy and rate trace.
        scenario_key = comparison["selected_municipality"]
        model = next(s for place, s in zip(places, scenarios)
                     if place == scenario_key)
    if filing_trial_donation is not None and not mortgage_present:
        return hold("FILING_TRIAL_REQUIRES_MORTGAGE_REVIEW")
    if first_year_filing_only:
        if amount is not None or type(filing_limit) is not int:
            return hold("ESTIMATE_INVALID")
    elif type(amount) is not int or not 0 <= amount <= 10**9:
        return hold("ESTIMATE_INVALID")
    caveats = ["SALARY_ONLY_ASSUMED", "LOCAL_TAX_RESIDENCE_UNCONFIRMED",
               "NATIONAL_TO_LOCAL_DEDUCTIONS_ASSUMED",
               "NO_OTHER_CREDITS_ASSUMED", ("FIRST_YEAR_TAX_RETURN_REQUIRED"
               if first_year_filing_only else "NO_TAX_RETURN_ONE_STOP_ASSUMED")]
    locality = hint.get("class")
    if adjustment:
        caveats.append("UNDER23_SALARY_ADJUSTMENT_ASSUMED")
    if zero_filing_evidence_missing:
        caveats.append("FILING_STRUCTURED_G20_G47_AND_OTHER_INCOME_REVIEW")
    if "basic_reference" not in fields:
        caveats.append("SOURCE_BASIC_ASSUMED_NOT_READ")
    if locality in ("STANDARD", "DESIGNATED"):
        caveats.append("MUNICIPALITY_FROM_DOCUMENT_ASSUMED")
    else:
        caveats.append("MUNICIPALITY_RATE_UNCERTAIN")
    if source_year != target_year:
        caveats.append("PRIOR_YEAR_CONDITIONS_CARRIED_FORWARD")
    if "BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW" in warnings:
        # Reader must have observed an explicitly blank native G26 box and
        # inserted zero provisionally; never certify zero as the actual amount.
        caveats.append("BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO")
    if mortgage_present:
        caveats.append("MORTGAGE_FILING_ONLY_PROVISIONAL" if first_year_filing_only
                       else "MORTGAGE_ONE_STOP_5PCT_MODEL_PROVISIONAL")
        if mortgage_deductions["mortgage_possible_unchanged"]:
            caveats.append("MORTGAGE_BALANCE_CHANGE_NOT_MODELLED")
        if mortgage_deductions["prior_year_under23_life_assumed"]:
            caveats.append("UNDER23_DEPENDENTS_ASSUMED_ELIGIBLE_NEXT_YEAR")
        if mortgage_deductions["prior_year_spouse_assumed"]:
            caveats.append("SPOUSE_ELIGIBILITY_ASSUMED_NEXT_YEAR")
        if mortgage_deductions["prior_year_adult_dependents_assumed"]:
            caveats.append("ADULT_DEPENDENT_ELIGIBILITY_ASSUMED_NEXT_YEAR")
        if mortgage_deductions["source_spouse_inferred_from_total"]:
            caveats.append("SOURCE_SPOUSE_DEDUCTION_INFERRED_FROM_TOTAL")
    if (mortgage_deductions is not None and
            mortgage_deductions["prior_year_adult_dependents_assumed"] and
            not mortgage_present):
        caveats.append("ADULT_DEPENDENT_ELIGIBILITY_ASSUMED_NEXT_YEAR")
    if any(fields.get(k, 0) for k in ("special_relative_count",
                                         "special_relative_deduction_reference",
                                         "spouse_income_reference")):
        caveats.append("FAMILY_DETAILS_UNVERIFIED")
    # Numeric-only, internally consistent calculation trace, no source text,
    # taxpayer identity, source address, or local document path.
    # Zero-income-levy cases have no marginal tax rate: zero explicitly.
    ratio_ppm = (int(model["special_ratio"] * 1_000_000)
                 if model is not None else 0)
    trace = {
        "R_SOURCE_YEAR": source_year,
        "R_SOURCE_BASIC": source_basic,
        "R_RESIDENT_DEDUCTIONS": resident_deductions,
        "R_RESIDENT_TAXABLE": (model["resident_taxable_income"]
                               if model is not None else 0),
        "R_RESIDENT_LEVY": (model["resident_income_levy"]
                           if model is not None else 0),
        "R_SPECIAL_RATIO_PPM": ratio_ppm,
        "R_SPECIAL_CAP": (int(model["special_20pct_cap"])
                          if model is not None else 0),
        "R_MODEL_LOCALITY": model_locality,
    }
    # A veto only at the sole numeric return: preserve prior HOLD reasons,
    # including their immutable source guards on manual re-edit.
    if (extracted.get("format") in ("PDF_TEXT", "PDF_PAGE_SELECTED")
            and "SPOUSE_AGE_AND_INCOME_REVIEW" in warnings
            and type(fields.get("spouse_income_reference")) is int
            and fields["spouse_income_reference"] == 0
            and "spouse_deduction_reference" not in fields
            and type(fields.get("spouse_eligibility_flag", 0)) is int
            and fields.get("spouse_eligibility_flag", 0) == 0):
        try:
            reconcile_mortgage_deductions(fields, source_year, target_year, source_basic,
                                          gross_source_income, projected_salary)
        except MortgageDeductionError as exc:
            return hold(str(exc))
        except (KeyError, TypeError, ValueError):
            return hold("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
    return {"status": "AUTO_REFERENCE", "limit": amount, "filing_higher_limit": filing_higher, "filing_limit": filing_limit,
            "filing_trial_donation": filing_trial_amount,
            "filing_trial_burden": filing_trial_burden,
            "mortgage_mode": mortgage_present, "first_year_filing_only": first_year_filing_only,
            "target_year": target_year,
            "salary_income": projected_salary, "reason": ";".join(caveats),
            "report_trace": trace}
