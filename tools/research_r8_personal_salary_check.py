"""Ordinary single-employer R8 salary/personal-relief crosscheck, synthetic only.

No automated source eligibility, real document reading, donation limit, Excel
or Web integration. Only exact, separately reviewed no-other-deduction facts.
"""
from audit_salary_donation_limit import BASIC, independent_nta_fifth_table_salary_income, standard_resident_levy_parts
from audit_withholding_reconciliation import progressive_income_tax, reconcile
from research_r8_personal_facts import relief_from_reviewed_facts
from research_kyoto_r9_levy_exemption import evaluate

FIELDS = {"subject_key","source_year","salary_gross","salary_reference","deductions_reference",
          "income_tax_withheld","social_insurance","basic_reference","under16_count","income_adjustment"}
CHECKS = {"salary_only_ordinary_year_end", "all_deductions_reviewed_no_others",
          "no_other_credits_or_local_reductions","under16_counts_reviewed_no_other_ordinary_dependents",
          "same_subject_source_reviewed"}

def check(*, source, reviewed_checks, national, resident, exemption, levy_facts):
    def hold(reason):
        return dict(status="HOLD", reason=reason, authority="NONE", donation_limit="NOT_EVALUATED")
    try:
        if type(reviewed_checks) is not dict or set(reviewed_checks)!=CHECKS or any(v is not True for v in reviewed_checks.values()):
            return hold("CONFIRMATION_REQUIRED")
        if type(source) is not dict or set(source)!=FIELDS or type(source["source_year"]) is not int or source["source_year"]!=2026:
            return hold("SOURCE_SCOPE")
        for k in FIELDS-{"subject_key"}:
            if type(source[k]) is not int or not 0<=source[k]<=10**12:
                return hold("SOURCE_AMOUNT_INVALID")
        gross, social, under16 = source["salary_gross"], source["social_insurance"], source["under16_count"]
        if (not 0<=social<=gross<=8500000 or under16>100 or source["income_adjustment"]!=0
                or source["income_tax_withheld"]>gross):
            return hold("SOURCE_SCOPE")
        income=independent_nta_fifth_table_salary_income(2026,gross)
        if source["salary_reference"]!=income:
            return hold("G05_SALARY_REFERENCE_MISMATCH")
        relief=relief_from_reviewed_facts(national=national,resident=resident,exemption=exemption)
        if relief["status"]!="REFERENCE_CLASSIFIED":
            return hold("PERSONAL_FACTS_UNRESOLVED")
        if any(snapshot["subject_key"]!=source["subject_key"] for snapshot in (national,resident,exemption)):
            return hold("SUBJECT_MISMATCH")
        if any(snapshot["aggregate_income"]!=income for snapshot in (national,resident,exemption)):
            return hold("SALARY_ONLY_INCOME_MISMATCH")
        # Source-only narrow scope: all dependents are under 16 and separately
        # confirmed, no spouse or other dependent deduction or credits.
        # Do not infer a child dependent count by counting the personal roster.
        local=evaluate(personal_exemption_facts=exemption,levy_facts=levy_facts)
        if (local["status"]!="REFERENCE_CLASSIFIED" or levy_facts["prior_total_income_after_loss"]!=income
                or levy_facts["same_livelihood_spouse_count"]!=0 or levy_facts["dependent_count"]!=under16
                or levy_facts["jan1_disabled"] is not False):
            return hold("RESIDENT_SCOPE")
        ncat=relief["parts"]["national_deduction"]["category"]
        rcat=relief["parts"]["resident_deduction"]["category"]
        if (ncat!=rcat or (ncat=="single_parent" and under16==0)
                or any(snapshot["has_confirmed_dependent"] is not (under16>0)
                       for snapshot in (national,resident))):
            return hold("PERSONAL_FAMILY_SCOPE")
        amounts=relief["amounts"]
        basic=next(v for upper,v in BASIC[2026] if income<=upper)
        if source["basic_reference"]!=basic:
            return hold("G46_BASIC_MISMATCH")
        expected_deductions=basic+social+amounts["national_deduction"]
        if source["deductions_reference"]!=expected_deductions:
            return hold("G06_DEDUCTIONS_MISMATCH")
        taxable=max(0,income-expected_deductions)//1000*1000
        principal=progressive_income_tax(taxable)
        source_expected=principal*1021//100000*100
        if (source_expected!=source["income_tax_withheld"] or
                reconcile(2026,source)["source_tax"]!="MATCH"):
            return hold("G08_SOURCE_TAX_MISMATCH")
        resident_deductions=430000+social+amounts["resident_deduction"]
        resident_taxable=max(0,income-resident_deductions)//1000*1000
        parts=(0,0) if local["income_levy_statutory_non_taxable"] else standard_resident_levy_parts(
            taxable=resident_taxable,personal_difference=50000+amounts["resident_personal_difference"],
            municipality="designated")
        return dict(status="REFERENCE_CROSSCHECK_ONLY",authority="NONE",donation_limit="NOT_EVALUATED",
                    salary_income=income,national_deductions=expected_deductions,
                    national_taxable=taxable,year_end_tax=source_expected,source_tax="MATCH",
                    resident_deductions=resident_deductions,resident_taxable=resident_taxable,
                    resident_income_levy_parts=parts,resident_income_levy=sum(parts),
                    statutory_income_levy_non_taxable=local["income_levy_statutory_non_taxable"],
                    filing_or_one_stop_tax_credit="NOT_EVALUATED")
    except (ValueError,TypeError,KeyError,StopIteration):
        return hold("INVALID_INPUT")
