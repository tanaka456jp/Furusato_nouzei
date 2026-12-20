"""Independent R8 income / R9 resident-tax personal relief audit.

Only for explicitly confirmed year-end status, ordinary resident taxpayer.
The special exemption gate is not the complete levy or donation calculation.
Never infer family status or eligibility from a withholding amount.
"""

def personal_relief(*, income_year, resident_year, national_total_income, resident_total_income,
                    national_category, resident_category, exemption_date_category):
    if (type(income_year) is not int or income_year != 2026
            or type(resident_year) is not int or resident_year != 2027):
        raise ValueError("YEAR_NOT_APPROVED")
    if any(type(x) is not int or x < 0 for x in (national_total_income,resident_total_income)):
        raise ValueError("TOTAL_INCOME_UNVERIFIED")
    # Caller supplies separately reviewed categories for each applicable date.
    allowed = {None, "none", "widow", "single_parent"}
    if any(x is not None and (type(x) is not str or x not in allowed)
           for x in (national_category,resident_category,exemption_date_category)):
        raise ValueError("PERSONAL_CATEGORY_UNSUPPORTED")
    def deduction(category, national, total_income):
        if category is None:
            return None
        if category == "none":
            return 0
        if total_income > 5_000_000:
            raise ValueError("PERSONAL_ELIGIBILITY_CONTRADICTS_INCOME")
        values = {"widow": (270_000,260_000), "single_parent": (350_000,300_000)}
        return values[category][0 if national else 1]
    if exemption_date_category in ("widow", "single_parent") and resident_total_income > 5_000_000:
        raise ValueError("PERSONAL_EXEMPTION_CATEGORY_CONTRADICTS_INCOME")
    special = (None if exemption_date_category is None else
               exemption_date_category != "none" and resident_total_income <= 1_350_000)
    return {"national_deduction":deduction(national_category,True,national_total_income),
            "resident_deduction":deduction(resident_category,False,resident_total_income),
            "special_resident_exemption":special,
            "ordinary_levy_and_donation_limit":"NOT_EVALUATED"}
