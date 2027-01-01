"""Local-only independent reconciliation for year-end-adjusted salary-only slips.

NO residential-tax decision notice. No PDF/PII is uploaded. Salary source
figures and separately confirmed family/filing facts are required. The
calculation uses independently maintained Fraction-based statutory oracles,
NOT formulas imported from the distributed workbook.

This strict v2 supports independently confirmed life/earthquake insurance
premiums when the optional `insurance` record is supplied. Income adjustments,
mortgage and other tax credits remain NOT COMPARABLE. Optional R8 personal
relief verifies national withholding and an R9 income levy only, never a
real donation ceiling. A non-exempt levy comparison additionally requires
standard component tax rates and an independently verified adjustment class. No real identifiers.
"""
import argparse
import json
from pathlib import Path

from audit_withholding_reconciliation import reconcile
from audit_insurance_deductions import calculate_insurance
from research_r8_personal_relief import personal_relief
from audit_salary_donation_limit import (
    independent_salary_ceiling,
    standard_resident_levy_parts,
    independent_nta_fifth_table_salary_income,
    verified_family_deductions,
)

REQUIRED_CONFIRMATIONS = (
    "year_end_adjusted",
    "one_salary_source",
    "no_other_income",
    "no_unmodelled_deductions",
    "no_tax_credits",
    "no_salary_income_adjustment",
    "nta_fifth_table_rechecked",
    "family_eligibility_confirmed",
    "resident_municipality_confirmed",
    "donation_filing_method_confirmed",
    "no_post_adjustment_changes",
)
FAMILY_KEYS = (
    "spouse", "general", "special", "elderly", "cohabiting_elderly", "under16",
)
SOURCE_KEYS = (
    "salary_gross", "salary_reference", "deductions_reference",
    "income_tax_withheld", "social_insurance",
)
WORKBOOK_KEYS = ("year", "donation_limit", "resident_income_levy")
ROOT_KEYS = ("year", "confirmations", "family", "source", "workbook", "municipality")


def _int(value):
    return type(value) is int and 0 <= value <= 10**12


def compare_case(case):
    """Return categorical findings only. Do not expose tax values or IDs."""
    def hold(reason):
        return {"status": "NOT_COMPARABLE", "reason": reason}
    if (not isinstance(case, dict) or not set(ROOT_KEYS) <= set(case)
            or set(case) - set(ROOT_KEYS) - {"insurance", "r8_personal_relief"}):
        return hold("UNEXPECTED_CASE_FIELDS")
    year = case["year"]
    if type(year) is not int or year not in (2025, 2026):
        return hold("UNAPPROVED_OR_MISSING_YEAR")
    conf = case["confirmations"]
    if (not isinstance(conf, dict) or set(conf) != set(REQUIRED_CONFIRMATIONS)
            or any(conf[k] is not True for k in REQUIRED_CONFIRMATIONS)):
        return hold("SALARY_ONLY_OR_DEDUCTIONS_NOT_CONFIRMED")
    source = case["source"]
    workbook = case["workbook"]
    family = case["family"]
    if (not isinstance(source, dict) or set(source) != set(SOURCE_KEYS)
            or any(not _int(source[k]) for k in SOURCE_KEYS)):
        return hold("SOURCE_FIELDS_INCOMPLETE_OR_INVALID")
    if (not isinstance(workbook, dict) or set(workbook) != set(WORKBOOK_KEYS)
            or type(workbook["year"]) is not int
            or any(not _int(workbook[k]) for k in ("donation_limit",
                                                   "resident_income_levy"))):
        return hold("WORKBOOK_RESULTS_INCOMPLETE_OR_INVALID")
    if workbook["year"] != year:
        return hold("SOURCE_AND_TARGET_YEAR_MISMATCH")
    if (not isinstance(family, dict) or set(family) != set(FAMILY_KEYS)
            or case["municipality"] not in ("standard", "designated")):
        return hold("UNVERIFIED_FAMILY_OR_MUNICIPALITY")
    if ("insurance" in case and
            case["insurance"] is not None and
            isinstance(case["insurance"], dict) and
            case["insurance"].get("verified_2026_under23_dependent") is True and
            not any(type(family[k]) is int and family[k] > 0
                    for k in ("under16", "general", "special"))):
        # Spouse/elderly relatives alone cannot prove an eligible under-23
        # dependent. Age within the general class still needs separate proof.
        return hold("UNDER23_DEPENDENT_NOT_IN_VERIFIED_FAMILY")
    # A verified under-16 or statutory *dependent* aged 19–22 contradicts
    # a blanket assertion that the R8 new-general-life exception is absent.
    # It does not establish what was applied on the employer's return: check
    # the submitted insurance declaration, contract class and slip remarks.
    # A general dependent may be >=23; do not determine age from that bucket.
    insurance = case.get("insurance")
    if (year == 2026 and isinstance(insurance, dict)
            and type(insurance.get("new_life")) is int
            and 0 < insurance["new_life"] <= 10**9
            and insurance.get("no_2026_under23_life_exception_confirmed") is True
            and insurance.get("verified_2026_under23_dependent", False) is False
            and any(type(family[k]) is int and 0 < family[k] <= 30
                    for k in ("under16", "special"))):
        return hold("R8_NEW_LIFE_DECLARATION_AND_DEPENDENT_REVIEW")
    if source["salary_gross"] > 20_000_000:
        return hold("NOT_YEAR_END_ADJUSTMENT_ELIGIBLE")
    if source["salary_gross"] <= 0 or source["salary_reference"] > source["salary_gross"]:
        return hold("INVALID_SOURCE_SALARY")
    # Reconstruct both years' actual Fifth Table, including the distinct
    # low-salary thresholds and 2026 special flat rows. This is independent
    # of the workbook, not a substitute for corroborating the source slip.
    gross, income = source["salary_gross"], source["salary_reference"]
    try:
        expected = independent_nta_fifth_table_salary_income(year, gross)
    except ValueError:
        return hold("SOURCE_SALARY_TABLE_REVIEW_REQUIRED")
    if income != expected:
        return hold("SOURCE_SALARY_NOT_RECONCILED_TO_NTA_TABLE")
    try:
        ins = (calculate_insurance(year=year, record=case["insurance"])
               if "insurance" in case else
               {"national_life": 0, "resident_life": 0,
                "national_earthquake": 0, "resident_earthquake": 0})
        deductions = verified_family_deductions(
            year=year, salary_income=income,
            social_insurance=source["social_insurance"], **family)
        relief = None
        if "r8_personal_relief" in case:
            # This is a separate, explicitly confirmed numeric-only route.
            # Never derive eligibility from marital status, family count,
            # the withholding amount, or a missing field on a PDF.
            r = case["r8_personal_relief"]
            keys = {"resident_year", "national_category", "resident_category",
                    "exemption_date_category", "ordinary_resident_confirmed",
                    "date_specific_eligibility_confirmed"}
            if (not isinstance(r, dict) or not keys <= set(r)
                    or set(r) - keys - {"resident_adjustment_class", "standard_rates_confirmed",
                                       "qualifying_child_inventory"}
                    or r["ordinary_resident_confirmed"] is not True
                    or r["date_specific_eligibility_confirmed"] is not True
                    or r["national_category"] not in ("widow", "single_parent")
                    or r["resident_category"] != r["national_category"]
                    or r["exemption_date_category"] != r["national_category"]
                    or family["spouse"] != "none"):
                return hold("R8_PERSONAL_RELIEF_ELIGIBILITY_UNCONFIRMED")
            # An independently verified single-parent category does NOT prove
            # the eligible child is in this case's dependent inventory. A
            # different dependent (e.g. an elderly parent) cannot substitute.
            # The national/levy totals alone cannot detect an omitted under-16.
            if r["national_category"] == "single_parent":
                child = r.get("qualifying_child_inventory")
                if (not isinstance(child, dict)
                        or set(child) != {"complete_inventory_match_confirmed",
                                          "deduction_date_bucket", "exemption_date_bucket"}
                        or child["complete_inventory_match_confirmed"] is not True
                        or child["deduction_date_bucket"] not in ("under16", "general", "special", "elderly")
                        or child["exemption_date_bucket"] != child["deduction_date_bucket"]
                        or family[child["deduction_date_bucket"]] <= 0):
                    return hold("R8_SINGLE_PARENT_CHILD_NOT_IN_VERIFIED_FAMILY")
            elif "qualifying_child_inventory" in r:
                return hold("R8_PERSONAL_RELIEF_ELIGIBILITY_UNCONFIRMED")
            classes = (("widow",) if r["resident_category"] == "widow"
                       else ("single_parent_mother", "single_parent_father"))
            if ("resident_adjustment_class" in r and r["resident_adjustment_class"] not in classes
                    or "standard_rates_confirmed" in r and type(r["standard_rates_confirmed"]) is not bool):
                return hold("R8_RESIDENT_RATES_OR_ADJUSTMENT_CLASS_UNCONFIRMED")
            relief = personal_relief(
                income_year=year, resident_year=r["resident_year"],
                national_total_income=income, resident_total_income=income,
                national_category=r["national_category"],
                resident_category=r["resident_category"],
                exemption_date_category=r["exemption_date_category"])
            deductions["national_deductions"] += relief["national_deduction"]
        elif deductions["resident_income_levy_exempt"]:
            return hold("RESIDENT_INCOME_LEVY_EXEMPT")
        if (deductions["national_deductions"] + ins["national_life"]
                + ins["national_earthquake"] != source["deductions_reference"]):
            return hold("SOURCE_DEDUCTIONS_INCLUDE_UNMODELLED_CREDITS_OR_DEDUCTIONS")
        source_check = reconcile(year, source)
        if source_check["source_tax"] != "MATCH":
            return hold("SOURCE_YEAR_END_TAX_NOT_RECONCILED")
        if relief is not None:
            # Independently verified ordinary-family exemption and the
            # 1.35m-yen personal exemption are alternative tests. False for
            # one is never evidence of a positive levy or donation ceiling.
            exempt = (relief["special_resident_exemption"]
                      or deductions["resident_income_levy_exempt"])
            expected_levy = 0
            if not exempt:
                adjustment_class = r.get("resident_adjustment_class")
                if (r.get("standard_rates_confirmed") is not True
                        or adjustment_class not in classes):
                    return {**hold("R8_RESIDENT_RATES_OR_ADJUSTMENT_CLASS_UNCONFIRMED"),
                            "source_tax": "MATCH", "donation_limit": "NOT_VERIFIED"}
                # Kyoto City's published statutory adjustment difference:
                # widow/father 10,000; mother 50,000. Do not subtract the
                # two nominal deductions (that would overstate a father's).
                diff = 50_000 if adjustment_class == "single_parent_mother" else 10_000
                resident_deductions = (deductions["resident_deductions"]
                                       + relief["resident_deduction"]
                                       + ins["resident_life"] + ins["resident_earthquake"])
                # Nonpositive rounded taxable income is distinct from
                # exemption by personal status or family-income threshold.
                taxable = max(0, income - resident_deductions) // 1000 * 1000
                expected_levy = sum(standard_resident_levy_parts(
                    taxable=taxable, personal_difference=deductions["personal_difference"] + diff,
                    municipality=case["municipality"]))
            matches = workbook["resident_income_levy"] == expected_levy
            reason = ("R8_PERSONAL_EXEMPT_RESIDENT_LEVY_ONLY" if exempt
                      else "R8_PERSONAL_CALCULATED_RESIDENT_LEVY_ONLY")
            return {"status": "NOT_COMPARABLE" if matches else "MISMATCH",
                    "reason": reason if matches else "R8_PERSONAL_RESIDENT_LEVY_MISMATCH",
                    "source_tax": "MATCH",
                    "resident_income_levy": ("MATCH_ZERO" if expected_levy == 0
                                             else "MATCH_POSITIVE") if matches else "MISMATCH",
                    "donation_limit": "NOT_VERIFIED"}
        independent = independent_salary_ceiling(
            year=year, salary_income=income,
            resident_deductions=(deductions["resident_deductions"]
                                 + ins["resident_life"]
                                 + ins["resident_earthquake"]),
            personal_difference=deductions["personal_difference"],
            municipality=case["municipality"])
    except (ValueError, KeyError, StopIteration, TypeError):
        return hold("OUT_OF_SCOPE_TAX_RULE_OR_UNVERIFIED_FAMILY")
    if (independent["thousand_yen_reference"] != workbook["donation_limit"]
            or independent["resident_income_levy"] !=
            workbook["resident_income_levy"]):
        return {"status": "MISMATCH", "reason": "INDEPENDENT_SALARY_OR_RESIDENT_TAX_DIFFERENCE"}
    return {"status": "MATCH_REFERENCE", "reason": "INDEPENDENT_1000_YEN_SALARY_ONLY_REFERENCE"}


def evaluate(cases, min_cases=5):
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise ValueError("INVALID_CASE_LIST")
    if type(min_cases) is not int or not 1 <= min_cases <= 100:
        raise ValueError("INVALID_MIN_CASE_COUNT")
    results = [compare_case(case) for case in cases]
    counts = {status: sum(x["status"] == status for x in results)
              for status in ("MATCH_REFERENCE", "MISMATCH", "NOT_COMPARABLE")}
    return {
        "schema": "furusato-salary-only-independent-review/v1",
        "resident_tax_notice_used": False,
        "private_input_stored_in_report": False,
        "cases_checked": len(results),
        "results": [{"index": i+1, **entry} for i,entry in enumerate(results)],
        "totals": counts,
        "review_stage": ("INDEPENDENT_SALARY_ONLY_REFERENCE_MATCHED"
                         if counts["MATCH_REFERENCE"] >= min_cases
                         and counts["MISMATCH"] == counts["NOT_COMPARABLE"] == 0
                         else "INDEPENDENT_REVIEW_INCOMPLETE"),
        "release_decision": "HOLD",
        "limitation": ("In-scope statutory thousand-yen reference only. "
                       "No real taxpayer source data included; official final "
                       "tax treatment and manual release review still required."),
    }


def _unique_json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            # Do not echo private keys or values in diagnostic output.
            raise ValueError("DUPLICATE_CASE_FIELD")
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(epilog=(
        "R8_NEW_LIFE_DECLARATION_AND_DEPENDENT_REVIEW: 令和8年分の新一般生命保険料、"
        "保険料控除申告書の23歳未満の扶養親族欄、源泉徴収票の摘要・生命保険料の控除額と"
        "扶養区分を手元で照合し、確認できた入力のみを訂正して再実行してください。"
        "未申告・選択・不明を人数だけで適用に変更しないでください。"))
    parser.add_argument("--input", type=Path, required=True,
                        help="Private local numeric-only JSON; NEVER upload to public CI")
    parser.add_argument("--summary", type=Path,
                        help="Optional anonymous categorical report, no source values")
    parser.add_argument("--min-cases", type=int, default=5)
    args = parser.parse_args()
    if args.summary is not None and args.input.resolve() == args.summary.resolve():
        raise ValueError("OUTPUT_MUST_NOT_OVERWRITE_PRIVATE_SOURCE")
    cases = json.loads(args.input.read_text(encoding="utf-8-sig"),
                       object_pairs_hook=_unique_json_object)
    result = evaluate(cases, min_cases=args.min_cases)
    if args.summary:
        # The existing path check cannot reserve the destination. Open it
        # exclusively so a late peer or a symlink is never overwritten.
        try:
            with args.summary.open("x", encoding="utf-8") as destination:
                destination.write(json.dumps(result, ensure_ascii=False, indent=2)+"\n")
        except FileExistsError:
            raise ValueError("REFUSE_TO_OVERWRITE_EXISTING_REPORT") from None
    print("SALARY_ONLY_REFERENCE="+result["review_stage"]+
          " MATCH="+str(result["totals"]["MATCH_REFERENCE"])+
          " MISMATCH="+str(result["totals"]["MISMATCH"])+
          " OUT_OF_SCOPE="+str(result["totals"]["NOT_COMPARABLE"])+
          " RELEASE=HOLD")
    return 0 if result["review_stage"] == "INDEPENDENT_SALARY_ONLY_REFERENCE_MATCHED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
