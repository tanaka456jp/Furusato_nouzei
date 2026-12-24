"""Limited independent Kyoto City R9 statutory non-taxability reference.

No final resident assessment, forest/environment levy, local discretionary
exemption or donation limit. Inputs are separately verified synthetic facts.
"""
from itertools import product
from research_r8_personal_facts import assess_category, tri, amount

FIELDS = {"resident_year", "municipality", "municipality_reviewed", "subject_key",
          "count_reviewed", "same_livelihood_spouse_count", "dependent_count",
          "prior_total_income_after_loss", "jan1_life_assistance", "jan1_minor",
          "jan1_disabled"}

def evaluate(*, personal_exemption_facts, levy_facts):
    def hold(code):
        return dict(status=code, authority="NONE", donation_limit="NOT_EVALUATED",
                    resident_tax="NOT_EVALUATED", forest_environment_tax="NOT_EVALUATED")
    try:
        if type(levy_facts) is not dict or set(levy_facts) != FIELDS:
            return hold("HOLD_INPUT")
        f=levy_facts
        if (type(f["resident_year"]) is not int or f["resident_year"] != 2027
                or f["municipality"] != "KyotoCity" or f["municipality_reviewed"] is not True
                or f["count_reviewed"] is not True):
            return hold("HOLD_JURISDICTION_OR_COUNTS")
        # Counts include verified eligible under-16 dependents, not simply
        # the number of children or the number receiving a deduction.
        spouse, dep = f["same_livelihood_spouse_count"], f["dependent_count"]
        if (type(spouse) is not int or spouse not in (0,1)
                or type(dep) is not int or not 0 <= dep <= 100):
            return hold("HOLD_INPUT")
        assessment = assess_category(scope="resident_exemption", facts=personal_exemption_facts)
        if assessment["status"] not in ("REFERENCE_CLASSIFIED","HOLD_FACTS_INCOMPLETE"):
            return hold("HOLD_PERSONAL_SCOPE")
        if f["subject_key"] != personal_exemption_facts["subject_key"]:
            return hold("HOLD_SUBJECT_MISMATCH")
        aggregate = personal_exemption_facts["aggregate_income"]  # before loss carry-forward
        net = f["prior_total_income_after_loss"]                    # after carry-forward
        if any(type(x) is not int or x < 0 for x in (aggregate, net)) or net > aggregate:
            return hold("HOLD_INCOME_BASIS")
        # A separately confirmed count uses R9's statutory income criteria.
        # Do not recompute it from child's income, marital snapshot or national counts.
        n = spouse + dep
        per_capita_threshold = 450_000 if n == 0 else 350_000*(1+n)+100_000+210_000
        income_threshold = 450_000 if n == 0 else 350_000*(1+n)+100_000+320_000
        possible_special = {c in ("widow","single_parent") for c in assessment["possible_categories"]}
        possibilities = set()
        for assistance, minor, disability, personal in product(
                tri(f["jan1_life_assistance"]),tri(f["jan1_minor"]),tri(f["jan1_disabled"]),possible_special):
            both = assistance or (aggregate <= 1_350_000 and (minor or disability or personal))
            # The per-capita threshold and income threshold are separate;
            # per-capita threshold uses aggregate and income levy uses net.
            possibilities.add((both or aggregate <= per_capita_threshold,
                               both or net <= income_threshold))
        cap_values = {p[0] for p in possibilities}
        income_values = {p[1] for p in possibilities}
        cap = next(iter(cap_values)) if len(cap_values)==1 else None
        income = next(iter(income_values)) if len(income_values)==1 else None
        # False means this statutory non-taxability route is not established,
        # not that a particular yen of tax or donation capacity is payable.
        out=hold("REFERENCE_CLASSIFIED" if cap is not None and income is not None else "HOLD_FACTS_INCOMPLETE")
        return dict(out, per_capita_statutory_non_taxable=cap, income_levy_statutory_non_taxable=income,
                    per_capita_threshold=per_capita_threshold,income_levy_threshold=income_threshold,
                    ordinary_levy_amount="NOT_EVALUATED")
    except (ValueError,TypeError,KeyError):
        return hold("HOLD_INPUT")
