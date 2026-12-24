"""Isolated factual reference for ordinary R8/R9 personal-relief evaluation.

This module is not called by the PDF, Excel, Web or donation calculation paths.
Assessment facts are supplied separately by a reviewer; nothing is inferred from
a withholding slip mark, source tax, age, name or an absent input.
"""
from itertools import product
import re

DATES = {"national_deduction": "2026-12-31",
         "resident_deduction": "2026-12-31",
         "resident_exemption": "2027-01-01"}
STATUSES = ("married", "unmarried_other", "divorced_husband", "widowed_husband")
FIELDS = {"assessment_date", "ordinary_resident", "facts_reviewed", "aggregate_income",
          "marital_status", "female", "deemed_marriage", "has_confirmed_dependent",
          "children_complete", "children", "subject_key", "reviewed_parent_role"}
CHILD_FIELDS = {"is_child", "same_livelihood", "aggregate_after_loss", "claimed_elsewhere"}

def tri(value):
    if value is None:
        return (False, True)
    if type(value) is not bool:
        raise ValueError("invalid tri-state")
    return (value,)

def amount(value, threshold):
    if value is None:
        return (False, True)
    if type(value) is not int or value < 0:
        raise ValueError("invalid income")
    return (value <= threshold,)

def child_possibilities(children, complete):
    # Each row is a separately confirmed child candidate, not a dependent count.
    # Existence can be known even when the roster is incomplete, absence cannot.
    exists = {False} if complete else {False, True}
    for child in children:
        if type(child) is not dict or set(child) != CHILD_FIELDS:
            raise ValueError("child shape")
        qualified = {is_child and same and income_ok and not other
                     for is_child, same, income_ok, other in product(
                         tri(child["is_child"]), tri(child["same_livelihood"]),
                         amount(child["aggregate_after_loss"], 620_000),
                         tri(child["claimed_elsewhere"]))}
        exists = {left or right for left, right in product(exists, qualified)}
    return exists

def result(status, category=None, **details):
    return dict(status=status, category=category, **details,
                authority="NONE", tax_calculation="NOT_EVALUATED",
                donation_limit="NOT_EVALUATED")

def assess_category(*, scope, facts):
    """Classify only when all assignments of unresolved facts give one category."""
    try:
        if type(scope) is not str or scope not in DATES:
            return result("HOLD_SCOPE")
        if type(facts) is not dict or set(facts) != FIELDS:
            return result("HOLD_INPUT")
        if (type(facts["subject_key"]) is not str or not re.fullmatch(r"[a-f0-9]{32}", facts["subject_key"])
                or (facts["reviewed_parent_role"] is not None and
                    (type(facts["reviewed_parent_role"]) is not str or facts["reviewed_parent_role"] not in ("father", "mother")))):
            return result("HOLD_INPUT")
        if type(facts["assessment_date"]) is not str or facts["assessment_date"] != DATES[scope]:
            return result("HOLD_DATE")
        if facts["ordinary_resident"] is not True or facts["facts_reviewed"] is not True:
            return result("HOLD_UNREVIEWED")
        if type(facts["children_complete"]) is not bool or type(facts["children"]) is not list or len(facts["children"]) > 100:
            return result("HOLD_INPUT")
        marital = facts["marital_status"]
        if marital is not None and (type(marital) is not str or marital not in (*STATUSES, "missing_spouse")):
            return result("HOLD_INPUT")
        # Do not infer a legal qualification for disappearance or a non-ordinary
        # assessment date. Those exceptional cases need a separate legal route.
        if marital == "missing_spouse":
            return result("HOLD_EXCEPTIONAL_MARITAL_STATUS")
        outcomes = set()
        income_ok = amount(facts["aggregate_income"], 5_000_000)
        female = tri(facts["female"])
        deemed = tri(facts["deemed_marriage"])
        dependent = tri(facts["has_confirmed_dependent"])
        existence = child_possibilities(facts["children"], facts["children_complete"])
        marital_values = STATUSES if marital is None else (marital,)
        for m, ok, woman, de_facto, dep, has_child in product(
                marital_values, income_ok, female, deemed, dependent, existence):
            if not ok or m == "married" or de_facto:
                outcomes.add("none")
            elif has_child:
                outcomes.add("single_parent")
            elif woman and (m == "widowed_husband" or (m == "divorced_husband" and dep)):
                outcomes.add("widow")
            else:
                outcomes.add("none")
        if len(outcomes) != 1:
            return result("HOLD_FACTS_INCOMPLETE", possible_categories=sorted(outcomes))
        category = next(iter(outcomes))
        return result("REFERENCE_CLASSIFIED", category,
                      possible_categories=[category], assessment_date=DATES[scope])
    except (TypeError, ValueError, KeyError):
        return result("HOLD_INPUT")


def relief_from_reviewed_facts(*, national, resident, exemption):
    """Combine independent snapshots; preserve unknown deductions and exemption.

    All snapshots refer to one ordinary person's R8 year. This research function
    does not bind identities, verify documents or determine final tax. Distinct
    income bases are allowed; no cross-date status copying occurs.
    """
    from research_r8_personal_relief import personal_relief
    scopes = (("national_deduction", national), ("resident_deduction", resident),
              ("resident_exemption", exemption))
    parts = {scope: assess_category(scope=scope, facts=facts) for scope, facts in scopes}
    if any(part["status"] not in ("REFERENCE_CLASSIFIED", "HOLD_FACTS_INCOMPLETE")
           for part in parts.values()):
        return dict(status="HOLD_INPUT_OR_SCOPE", parts=parts, authority="NONE",
                    tax_calculation="NOT_EVALUATED", donation_limit="NOT_EVALUATED")
    # Opaque matching keys detect accidental row mixing, not authentic identity.
    if len({snapshot["subject_key"] for snapshot in (national, resident, exemption)}) != 1:
        return dict(status="HOLD_SUBJECT_MISMATCH", parts=parts, authority="NONE",
                    tax_calculation="NOT_EVALUATED", donation_limit="NOT_EVALUATED")
    for key in ("marital_status", "female", "deemed_marriage", "reviewed_parent_role"):
        if national[key] is not None and resident[key] is not None and national[key] != resident[key]:
            return dict(status="HOLD_SAME_DATE_FACT_CONFLICT", parts=parts, authority="NONE",
                        tax_calculation="NOT_EVALUATED", donation_limit="NOT_EVALUATED")
    ni, ri, ei = (snapshot["aggregate_income"] for snapshot in (national, resident, exemption))
    # The resident deduction and exemption use the same prior-year total income.
    # A difference or unknown income cannot be repaired by another snapshot.
    if any(type(x) is not int or x < 0 for x in (ni, ri, ei)) or ri != ei:
        return dict(status="HOLD_INCOME_BASIS", parts=parts, authority="NONE",
                    tax_calculation="NOT_EVALUATED", donation_limit="NOT_EVALUATED")
    try:
        amounts = personal_relief(income_year=2026, resident_year=2027,
                                  national_total_income=ni, resident_total_income=ri,
                                  national_category=parts["national_deduction"]["category"],
                                  resident_category=parts["resident_deduction"]["category"],
                                  exemption_date_category=parts["resident_exemption"]["category"])
    except ValueError:
        return dict(status="HOLD_INCOME_BASIS", parts=parts, authority="NONE",
                    tax_calculation="NOT_EVALUATED", donation_limit="NOT_EVALUATED")
    resident_category = parts["resident_deduction"]["category"]
    # Statutory adjustment difference is not the national-minus-local
    # deduction amount. The single-parent father/mother role is reviewed
    # separately; do not infer it from a sex flag or a withholding-slip mark.
    difference = ({"father": 10_000, "mother": 50_000}.get(resident["reviewed_parent_role"])
                  if resident_category == "single_parent" else
                  {"none": 0, "widow": 10_000}.get(resident_category))
    amounts["resident_personal_difference"] = difference
    return dict(status=("REFERENCE_CLASSIFIED" if all(p["status"] == "REFERENCE_CLASSIFIED"
                for p in parts.values()) and difference is not None else "HOLD_FACTS_INCOMPLETE"), parts=parts, amounts=amounts,
                authority="NONE", tax_calculation="NOT_EVALUATED", donation_limit="NOT_EVALUATED")
