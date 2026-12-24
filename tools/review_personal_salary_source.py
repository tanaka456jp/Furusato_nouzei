"""Explicit, local R8 salary source review adapter for ordinary Kyoto R9 only.

No PDF mark inference or source editing; no automatic Excel/Web adoption.
Returns a conditional special-deduction boundary, NOT a final filing or
one-stop limit. Only a separately reviewed source and exact same-row facts.
"""
import hashlib
import json
import re
from fractions import Fraction
from research_r8_personal_salary_check import check, FIELDS as CHECK_FIELDS
from research_r8_personal_facts import relief_from_reviewed_facts
from withholding_reader import finish, reject_duplicate_json_members

SOURCE_FIELDS = CHECK_FIELDS - {"subject_key", "source_year"}
SOURCE_SCHEMA = "furusato-personal-source-review/v1"
REVIEW_SCHEMA = "furusato-personal-facts-review/v1"
REVIEW_FIELDS = {"schema", "source_sha256", "reviewed_checks", "national",
                 "resident", "exemption", "levy_facts"}
RATES = ((1_950_000, 84_895), (3_300_000, 79_790), (6_950_000, 69_580),
         (9_000_000, 66_517), (18_000_000, 56_307), (40_000_000, 49_160),
         (10**12, 44_055))


def pin_source(source):
    """Bind exact typed source fields to the opaque per-row key.
    Caller-assigned key and digest are consistency checks, not authentication.
    """
    if (type(source) is not dict or set(source) != {"schema", "subject_key", "raw"}
            or source["schema"] != SOURCE_SCHEMA
            or type(source["subject_key"]) is not str
            or not re.fullmatch(r"[a-f0-9]{32}", source["subject_key"])):
        raise ValueError("SOURCE_REVIEW_SHAPE")
    raw = source["raw"]
    if (type(raw) is not dict or set(raw) != {"schema", "year", "fields"}
            or raw["schema"] != "furusato-withholding/v1"
            or type(raw["year"]) is not int or raw["year"] != 2026
            or type(raw["fields"]) is not dict or set(raw["fields"]) != SOURCE_FIELDS
            or any(type(v) is not int or not 0 <= v <= 10**12 for v in raw["fields"].values())):
        raise ValueError("SOURCE_SCOPE")
    # The normal reader drops unknown fields; validate raw shape first and
    # refuse any transformation, missing field or warning from its finish().
    parsed = finish(raw["year"], raw["fields"], "STRUCTURED_JSON")
    if (parsed["status"] != "READY_FOR_EXCEL_CROSSCHECK" or parsed["warnings"] != []
            or parsed["fields"] != raw["fields"] or parsed["year"] != raw["year"]):
        raise ValueError("SOURCE_READER_HOLD")
    return hashlib.sha256(json.dumps(source, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def snapshot_primitive(value):
    """Bounded detached primitive tree for local callable as well as stdin.
    No caller-owned collections are consulted after capture.
    """
    remaining = 10_000
    def copy_one(v, depth):
        nonlocal remaining
        remaining -= 1
        if remaining < 0 or depth > 16:
            raise ValueError("REVIEW_INPUT_INVALID")
        if v is None or type(v) is bool:
            return v
        if type(v) is int and -10**12 <= v <= 10**12:
            return v
        if type(v) is str and len(v) <= 4096:
            return v
        if type(v) is list:
            return [copy_one(x, depth+1) for x in v]
        if type(v) is dict:
            if any(type(k) is not str or len(k) > 128 for k in v):
                raise ValueError("REVIEW_INPUT_INVALID")
            return {k:copy_one(x, depth+1) for k,x in v.items()}
        raise ValueError("REVIEW_INPUT_INVALID")
    return copy_one(value, 0)


def reviewed_reference(source, review):
    """Evaluate only the source-bound numeric review; don't modify source/row."""
    def hold(reason):
        return dict(status="HOLD", reason=reason, donation_limit="NOT_EVALUATED",
                    authority="NONE", filing_limit="NOT_EVALUATED", one_stop_limit="NOT_EVALUATED")
    # Capture each primitive tree once; subsequent pin, crosscheck and
    # calculation use only the detached snapshots.
    try:
        source = snapshot_primitive(source)
        review = snapshot_primitive(review)
    except (ValueError, TypeError, RuntimeError, RecursionError):
        return hold("REVIEW_INPUT_INVALID")
    try:
        pin = pin_source(source)
    except (TypeError, KeyError, ValueError, OverflowError) as exc:
        return hold(str(exc) if str(exc) in ("SOURCE_REVIEW_SHAPE", "SOURCE_SCOPE", "SOURCE_READER_HOLD")
                    else "SOURCE_REVIEW_INVALID")
    try:
        if (type(review) is not dict or set(review) != REVIEW_FIELDS
                or review["schema"] != REVIEW_SCHEMA or type(review["source_sha256"]) is not str
                or review["source_sha256"] != pin):
            return hold("SOURCE_REVIEW_PIN_MISMATCH")
        source_fields = dict(source["raw"]["fields"], source_year=2026, subject_key=source["subject_key"])
        args = {k: review[k] for k in REVIEW_FIELDS - {"schema", "source_sha256"}}
        cross = check(source=source_fields, **args)
        if cross["status"] != "REFERENCE_CROSSCHECK_ONLY":
            return hold(cross["reason"])
        relief = relief_from_reviewed_facts(national=review["national"],resident=review["resident"],
                                          exemption=review["exemption"])
        if relief["status"] != "REFERENCE_CLASSIFIED":
            return hold("PERSONAL_FACTS_UNRESOLVED")
        diff = 50_000 + relief["amounts"]["resident_personal_difference"]
        basic = source_fields["basic_reference"]
        basis = cross["resident_taxable"] - diff - max(0, basic - 480_000)
        ratio = Fraction(9, 10) if basis < 0 else next(Fraction(r,100_000) for upper,r in RATES if basis <= upper)
        city, pref = cross["resident_income_levy_parts"]
        # The city and prefectural 20% caps are separate; rounded levy
        # amounts from the crosscheck can differ from an exact 4:1 split.
        # Take the stricter rational limit, floor to thousand yen.
        # This is still a conditional special-credit boundary: other modes,
        # exact actual rounding and final burden are not authenticated.
        upper = min(Fraction(2_000)+Fraction(city,5)/(ratio*Fraction(4,5)),
                    Fraction(2_000)+Fraction(pref,5)/(ratio*Fraction(1,5)),
                    Fraction(cross["salary_income"]*3,10))
        boundary = max(0,int(upper)//1000*1000) if city and pref else 0
        status = ("REFERENCE_NO_INCOME_LEVY" if city+pref == 0 else
                  "REFERENCE_SPECIAL_CAP_ONLY" if boundary > 2000 else "REFERENCE_NO_FULL_SPECIAL_CAP")
        return dict(status=status,
                    authority="NONE", donation_limit="NOT_EVALUATED",
                    filing_limit="NOT_EVALUATED", one_stop_limit="NOT_EVALUATED",
                    year_end_tax=cross["year_end_tax"], salary_income=cross["salary_income"],
                    national_deductions=cross["national_deductions"],
                    resident_deductions=cross["resident_deductions"],
                    resident_taxable=cross["resident_taxable"],
                    resident_income_levy_parts=[city,pref], resident_income_levy=city+pref,
                    statutory_income_levy_non_taxable=cross["statutory_income_levy_non_taxable"],
                    ratio_basis=basis, special_ratio_ppm=int(ratio*1_000_000),
                    city_special_cap=city//5,pref_special_cap=pref//5,
                    special_credit_boundary_reference=boundary,
                    exact_actual_burden="NOT_EVALUATED")
    except (KeyError,TypeError,ValueError,StopIteration,OverflowError):
        return hold("REVIEW_INPUT_INVALID")


def main():
    # Explicit local command; no filesystem write or outgoing request.
    # Error messages must not echo user data, unknown keys or source digest.
    import sys
    try:
        raw=sys.stdin.buffer.read(200_001)
        if len(raw)>200_000: raise ValueError("input limit")
        data=json.loads(raw.decode("utf-8"),object_pairs_hook=reject_duplicate_json_members)
        if type(data) is not dict or set(data)!={"source","review"}:
            raise ValueError("input shape")
        out=reviewed_reference(data["source"],data["review"])
    except (ValueError,TypeError,KeyError,RecursionError,UnicodeError):
        out=dict(status="HOLD",reason="REVIEW_INPUT_INVALID",authority="NONE",
                 donation_limit="NOT_EVALUATED",filing_limit="NOT_EVALUATED",one_stop_limit="NOT_EVALUATED")
    print(json.dumps(out,ensure_ascii=True,sort_keys=True))
    return 0 if out["status"].startswith("REFERENCE_") else 2

if __name__ == "__main__":
    raise SystemExit(main())
