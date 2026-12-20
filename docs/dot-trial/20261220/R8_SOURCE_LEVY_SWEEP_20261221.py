"""Numerical cross-check; a second arithmetic implementation, not independent AI review."""
import itertools, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'tools'))
from audit_withholding_reconciliation import reconcile
from audit_salary_donation_limit import standard_resident_levy_parts

def main():
    components=0
    for taxable,diff,city in itertools.product(
        list(range(0,301_000,1000))+[1_999_000,2_000_000,2_001_000,2_040_000,3_000_000],
        [50_000,60_000,100_000,150_000,160_000,200_000,260_000],
        ["standard","designated"]
    ):
        if taxable<=2_000_000: base=min(taxable,diff)
        else: base=max(50_000,diff-(taxable-2_000_000))
        percentages=[(6,3),(4,2)] if city=="standard" else [(8,4),(2,1)]
        expected=tuple(max(0,taxable*g-base*c)//10000*100 for g,c in percentages)
        got=standard_resident_levy_parts(taxable=taxable,personal_difference=diff,municipality=city)
        assert got==expected,(taxable,diff,city,got,expected)
        components+=1
    withholding=0
    for year,delta,reported in itertools.product((2025,2026),range(-100,2501),(0,100)):
        fields={"salary_reference":1_800_000,"deductions_reference":1_800_000-delta,
                "income_tax_withheld":reported,"mortgage_possible_credit":1000}
        # Independent threshold; true before-credit income tax, not merely
        # the zero figure left after final 100-yen withholding truncation.
        outcome="MATCH" if delta<1000 and reported==0 else "NOT_COMPARABLE"
        r=reconcile(year,fields);assert r["source_tax"]==outcome,(year,delta,reported,r)
        assert r["donation_limit"]=="NOT_VERIFIED"
        withholding+=1
    print("independently formulated component cross-checks",components)
    print("source-tax floor/unknown-credit cross-checks",withholding)
if __name__=="__main__": main()
