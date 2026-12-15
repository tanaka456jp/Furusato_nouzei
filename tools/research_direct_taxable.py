"""Research only: direct taxable inputs for high-income ordinary + general long-land.
No workbook/runtime import, no exact rounding, no certified donation ceiling.
"""
from fractions import Fraction as F
from dataclasses import dataclass

BRACKETS = ((1950000,5,0),(3300000,10,97500),(6950000,20,427500),
            (9000000,23,636000),(18000000,33,1536000),
            (40000000,40,2796000),(None,45,4796000))

def rate_and_tax(amount):
    for ceiling, rate, deduction in BRACKETS:
        if ceiling is None or amount <= ceiling:
            return rate, F(amount*rate,100)-deduction
    raise AssertionError("unreachable")

@dataclass(frozen=True)
class DirectCase:
    year: int
    national_ordinary: int
    national_long_land: int
    resident_ordinary: int
    resident_long_land: int
    total_income: int
    personal_difference: int
    standard_conditions_confirmed: bool
    same_taxable: bool = False

def benchmark(c, donation):
    # Exact integer inputs; a restricted synthetic model, not tax advice.
    if type(c.year) is not int or c.year != 2026 or c.standard_conditions_confirmed is not True:
        raise ValueError("RESEARCH_SCOPE")
    amounts = (c.national_ordinary,c.national_long_land,c.resident_ordinary,
               c.resident_long_land,c.total_income,c.personal_difference,donation)
    if any(type(x) is not int or x<0 for x in amounts):
        raise ValueError("INTEGER_INPUT_REQUIRED")
    if not 25000000<c.total_income<=200000000:
        raise ValueError("RESEARCH_HIGH_INCOME_SCOPE")
    if c.same_taxable and (c.national_ordinary,c.national_long_land)!=(c.resident_ordinary,c.resident_long_land):
        raise ValueError("SAME_TAXABLE_CONFLICT")
    if any(x%1000 for x in amounts[:4]):
        raise ValueError("TAXABLE_THOUSANDS_REQUIRED")
    if (max(sum(amounts[:2]),sum(amounts[2:4]))>c.total_income or
        min(amounts[:4])<=0 or c.personal_difference>=c.resident_ordinary):
        raise ValueError("INCONSISTENT_TAXABLE_OR_RATE_BASE")
    # Ordinary deduction only: reject crossover to land, other income,
    # tax credits, other donations, special rates, loss or rounding cases.
    # Caller confirms standard conditions; this is NOT a production gate.
    x=max(0,donation-2000)
    if donation<2000 or donation*10>c.total_income*3 or x>c.national_ordinary:
        raise ValueError("TRIAL_OUTSIDE_RESEARCH_SCOPE")
    rate,_=rate_and_tax(c.resident_ordinary-c.personal_difference)
    ratio=F(90,100)-F(rate,100)*F(1021,1000)
    n_before=(rate_and_tax(c.national_ordinary)[1]+F(c.national_long_land*15,100))*F(1021,1000)
    n_after=(rate_and_tax(c.national_ordinary-x)[1]+F(c.national_long_land*15,100))*F(1021,1000)
    levy=F(c.resident_ordinary,10)+F(c.resident_long_land,20)
    special_cap=levy/5
    basic=F(x,10)
    special=min(x*ratio,special_cap)
    nominal=F(2000)+special_cap/ratio
    return {"status":"RESEARCH_ONLY_RELEASE_HOLD","resident_levy_before":levy,
            "national_before_unrounded":n_before,"national_saving_unrounded":n_before-n_after,
            "special_ratio":ratio,"special_cap":special_cap,
            "nominal_cap_formula_not_actual_limit":nominal,
            "trial_basic_unrounded":basic,"trial_special_unrounded":special,
            "trial_cost_unrounded":donation-(n_before-n_after)-basic-special}

def national_rounding_interval(c, donation, ordinary_remainder=None):
    """Bound national tax savings only, before withholding settlement.
    A direct taxable amount rounded down to thousands loses 0..999 yen
    of the pre-rounding ordinary base. The donation is fully allocated
    to ordinary income in this restricted research model.
    No local rounding or certified ceiling is inferred.
    """
    result=benchmark(c,donation)
    x=donation-2000
    def annual(ordinary):
        amount=ordinary//1000*1000
        principal=rate_and_tax(amount)[1]+F(c.national_long_land*15,100)
        assert principal.denominator==1
        principal=int(principal)
        return principal+principal*21//1000
    before=annual(c.national_ordinary)
    if ordinary_remainder is not None:
        if type(ordinary_remainder) is not int or not 0<=ordinary_remainder<=999:
            raise ValueError("ORDINARY_REMAINDER_INVALID")
        remainders=(ordinary_remainder,)
    else:
        remainders=(0,999)
    savings=[before-annual(c.national_ordinary+r-x) for r in remainders]
    return {"status":"RESEARCH_ONLY_RELEASE_HOLD",
            "national_saving_min":min(savings),"national_saving_max":max(savings),
            "remainder_confirmed":ordinary_remainder is not None,
            "local_rounding":"NOT_MODELED",
            "certified_limit":None}

def combined_rounding_interval(c, donation, municipality, ordinary_remainder=None):
    """Restricted 2026 research; separate municipal and prefectural levy.
    Assumes standard rates and no other credits or donations. The high
    income scope has no adjustment credit. Annual national tax before
    withholding settlement; local final income levy rounded down per part.
    Not a production calculation or a certified maximum.
    """
    if municipality not in ("standard","designated"):
        raise ValueError("MUNICIPALITY_REQUIRED")
    r=benchmark(c,donation)
    national=national_rounding_interval(c,donation,ordinary_remainder)
    x=donation-2000
    shares=(F(3,5),F(2,5)) if municipality=="standard" else (F(4,5),F(1,5))
    def floor100(v): return int(v//100)*100
    def ceil(v): return -(-v//1)
    parts=[]
    for share in shares:
        gross=r["resident_levy_before"]*share
        basic=F(x,10)*share
        special=min(x*r["special_ratio"]*share,gross/5)
        # Final income-levy rounding is equivalent to rounding the
        # combined credit up to a yen when gross is integral.
        assert gross.denominator==1
        before=floor100(gross)
        credit=ceil(basic+special)
        after=floor100(max(F(0),gross-credit))
        assert after==floor100(max(F(0),gross-basic-special))
        parts.append({"before":before,"after":after,
                      "special_cap":gross/5,"special_unrounded":special,
                      "credit_rounded":credit,"saving":before-after})
    local_saving=sum(p["saving"] for p in parts)
    return {"status":"RESEARCH_ONLY_RELEASE_HOLD","local_parts":parts,
            "local_saving":local_saving,
            "national_saving_min":national["national_saving_min"],
            "national_saving_max":national["national_saving_max"],
            "cost_min":donation-local_saving-national["national_saving_max"],
            "cost_max":donation-local_saving-national["national_saving_min"],
            "certified_limit":None}

def research_grid(c, municipality):
    """Exhaustive 1,000-yen candidates within the ordinary-only scope.
    Not an all-yen or cross-bucket maximum. No production ceiling.
    The x=donation-2000 grid is divisible by 1000, so the ordinary
    pre-rounding remainder does not change national savings.
    """
    return _research_grid(c,municipality,False)

def research_cross_bucket_grid(c,municipality,ordinary_remainder,land_remainder):
    """Restricted grid, explicit zero remainders; not a certified maximum."""
    if any(type(x) is not int or x!=0 for x in (ordinary_remainder,land_remainder)):
        raise ValueError("EXACT_ZERO_REMAINDERS_REQUIRED")
    result=_research_grid(c,municipality,True)
    result["scope"]="ordinary_and_general_long_land"
    return result

def _research_grid(c,municipality,include_land):
    b=benchmark(c,2000)
    if municipality not in ("standard","designated"):
        raise ValueError("MUNICIPALITY_REQUIRED")
    upper=min(c.national_ordinary+(c.national_long_land if include_land else 0)+2000,c.total_income*3//10)//1000*1000
    assert (upper-2000)//1000+1<=60000
    shares=(3,2) if municipality=="standard" else (4,1)
    levy=int(b["resident_levy_before"])
    ratio=int(b["special_ratio"]*100000)
    def annual(amount,land):
        principal=int(rate_and_tax(amount)[1])+land*15//100
        return principal+principal*21//1000
    initial=annual(c.national_ordinary,c.national_long_land)
    def cost(d):
        x=d-2000
        local=0
        for share in shares:
            gross=levy*share//5
            # Basic + capped special in units of 1/500000 yen.
            credit_num=x*10000*share+min(x*ratio*share,gross*100000)
            local+=(gross//100-max(0,gross*500000-credit_num)//50000000)*100
        ordinary_applied=min(x,c.national_ordinary)
        land_applied=x-ordinary_applied
        assert include_land or land_applied==0
        return d-(initial-annual(c.national_ordinary-ordinary_applied,c.national_long_land-land_applied))-local
    best=None
    for d in range(2000,upper+1,1000):
        if cost(d)<=2000:
            best=d
    return {"status":"RESEARCH_ONLY_RELEASE_HOLD","grid_upper":upper,
            "checked_count":(upper-2000)//1000+1,"last_passing_grid_point":best,
            "boundary_passes":best==upper,"certified_limit":None}

def research_cross_bucket_trial(c, donation, municipality, ordinary_remainder, land_remainder):
    """Research only: explicit zero pre-rounding remainders, general long land.
    Preserve the original resident special-credit rate basis. No other
    income, special deductions, credits, donations or loss carryovers.
    """
    b=benchmark(c,2000)
    if municipality not in ("standard","designated"):
        raise ValueError("MUNICIPALITY_REQUIRED")
    if any(type(x) is not int or x!=0 for x in (ordinary_remainder,land_remainder)):
        raise ValueError("EXACT_ZERO_REMAINDERS_REQUIRED")
    if (type(donation) is not int or donation<2000 or donation%1000 or
        donation*10>c.total_income*3 or donation-2000>c.national_ordinary+c.national_long_land):
        raise ValueError("CROSS_TRIAL_SCOPE")
    x=donation-2000
    ordinary_applied=min(x,c.national_ordinary)
    land_applied=x-ordinary_applied
    def annual(n,l):
        principal=rate_and_tax(n)[1]+F(l*15,100)
        assert principal.denominator==1
        return int(principal)+int(principal)*21//1000
    saving=annual(c.national_ordinary,c.national_long_land)-annual(c.national_ordinary-ordinary_applied,c.national_long_land-land_applied)
    shares=(F(3,5),F(2,5)) if municipality=="standard" else (F(4,5),F(1,5))
    local=0
    for share in shares:
        gross=b["resident_levy_before"]*share
        credit=F(x,10)*share+min(x*b["special_ratio"]*share,gross/5)
        local+=int(gross//100-max(F(0),gross-credit)//100)*100
    return {"status":"RESEARCH_ONLY_RELEASE_HOLD","ordinary_applied":ordinary_applied,
            "land_applied":land_applied,"national_saving":saving,"local_saving":local,
            "cost":donation-saving-local,"certified_limit":None}

if __name__=="__main__":
    import unittest
    class ResearchTests(unittest.TestCase):
        def setUp(self):
            self.c=DirectCase(2026,3500000,160000000,3500000,160000000,163500000,0,True,True)
        def test_high_income_baseline(self):
            r=benchmark(self.c,2000)
            self.assertEqual(r["resident_levy_before"],8350000)
            self.assertEqual(r["special_cap"],1670000)
            self.assertEqual(r["special_ratio"],F(6958,10000))
            self.assertEqual(r["national_before_unrounded"],F(24272500*1021,1000))
            self.assertEqual(r["trial_cost_unrounded"],2000)
        def test_crossing_rate_not_nominal_limit(self):
            r=benchmark(self.c,202000)
            self.assertEqual(r["trial_cost_unrounded"],2000)
            r=benchmark(self.c,203000)
            self.assertEqual(r["trial_cost_unrounded"],F(21021,10))
            self.assertGreater(r["nominal_cap_formula_not_actual_limit"],2400000)
        def test_different_taxable_bases(self):
            c=DirectCase(2026,3500000,160000000,3200000,160000000,164000000,0,True)
            self.assertEqual(benchmark(c,2000)["special_ratio"],F(7979,10000))
        def test_rounding_uncertainty(self):
            # Unrelated synthetic inputs; no real taxpayer records.
            c=DirectCase(2026,5100000,51000000,5100000,51000000,57000000,0,True,True)
            r=national_rounding_interval(c,2501)
            self.assertEqual((r["national_saving_min"],r["national_saving_max"]),(0,204))
            self.assertIsNone(r["certified_limit"])
            self.assertEqual(national_rounding_interval(c,2501,501)["national_saving_min"],0)
            self.assertEqual(national_rounding_interval(c,2501,500)["national_saving_min"],204)
        def test_rounding_interval_exhaustive(self):
            c=DirectCase(2026,3400000,47000000,3400000,47000000,52000000,0,True,True)
            for donation in (2000,2001,2999,3000,101999,102000,102001,252537):
                interval=national_rounding_interval(c,donation)
                observed=[national_rounding_interval(c,donation,i)["national_saving_min"] for i in range(1000)]
                self.assertEqual((min(observed),max(observed)),(interval["national_saving_min"],interval["national_saving_max"]))
        def test_invalid_remainder(self):
            for x in (-1,1000,True,"0",1.5):
                with self.assertRaises(ValueError):
                    national_rounding_interval(self.c,2000,x)
        def test_combined_rounding(self):
            c=DirectCase(2026,5100000,51000000,5100000,51000000,57000000,0,True,True)
            for muni,before,after in (
                ("standard",[1836000,1224000],[1835700,1223800]),
                ("designated",[2448000,612000],[2447600,611900])):
                r=combined_rounding_interval(c,2501,muni)
                self.assertEqual([p["before"] for p in r["local_parts"]],before)
                self.assertEqual([p["after"] for p in r["local_parts"]],after)
                self.assertEqual(r["local_saving"],500)
                self.assertEqual((r["cost_min"],r["cost_max"]),(1797,2001))
                self.assertIsNone(r["certified_limit"])
        def test_local_cap_separate(self):
            c=DirectCase(2026,5100000,51000000,5100000,51000000,57000000,0,True,True)
            for muni,caps in (("standard",[367200,244800]),("designated",[489600,122400])):
                r=combined_rounding_interval(c,1002000,muni,0)
                self.assertEqual([p["special_cap"] for p in r["local_parts"]],caps)
                self.assertEqual([p["special_unrounded"] for p in r["local_parts"]],caps)
                self.assertEqual(r["local_saving"],712000)
        def test_combined_scope(self):
            for muni in ("unknown","",None):
                with self.assertRaises(ValueError):
                    combined_rounding_interval(self.c,2000,muni)
            self.assertEqual(combined_rounding_interval(self.c,2000,"standard")["cost_max"],2000)
        def test_grid_full_scan_matches_fraction_model(self):
            c=DirectCase(2026,3400000,47000000,3400000,47000000,52000000,0,True,True)
            for muni in ("standard","designated"):
                r=research_grid(c,muni)
                expected=max(d for d in range(2000,r["grid_upper"]+1,1000)
                             if combined_rounding_interval(c,d,muni)["cost_max"]<=2000)
                self.assertEqual(r["last_passing_grid_point"],expected)
                self.assertEqual(r["checked_count"],3401)
                self.assertIsNone(r["certified_limit"])
        def test_grid_boundary_is_not_a_limit(self):
            c=DirectCase(2026,1000,50000000,1000,50000000,51000000,0,True,True)
            r=research_grid(c,"standard")
            self.assertTrue(r["boundary_passes"])
            self.assertEqual(r["last_passing_grid_point"],3000)
            self.assertIsNone(r["certified_limit"])
        def test_cross_bucket_allocation(self):
            c=DirectCase(2026,100000,50000000,100000,50000000,52000000,0,True,True)
            for d,a,l in ((101000,99000,0),(102000,100000,0),(103000,100000,1000)):
                r=research_cross_bucket_trial(c,d,"standard",0,0)
                self.assertEqual((r["ordinary_applied"],r["land_applied"]),(a,l))
                self.assertIsNone(r["certified_limit"])
                if l==0:
                    q=combined_rounding_interval(c,d,"standard",0)
                    self.assertEqual(r["cost"],q["cost_max"])
            before=research_cross_bucket_trial(c,102000,"standard",0,0)
            after=research_cross_bucket_trial(c,103000,"standard",0,0)
            self.assertIn(after["national_saving"]-before["national_saving"],(153,154))
        def test_cross_grid_full_scan_fraction_oracle(self):
            c=DirectCase(2026,100000,50000000,100000,50000000,52000000,0,True,True)
            for muni in ("standard","designated"):
                r=research_cross_bucket_grid(c,muni,0,0)
                expected=max(d for d in range(2000,r["grid_upper"]+1,1000)
                             if research_cross_bucket_trial(c,d,muni,0,0)["cost"]<=2000)
                self.assertEqual(r["last_passing_grid_point"],expected)
                self.assertEqual(r["checked_count"],15599)
                self.assertGreater(r["last_passing_grid_point"],102000)
                self.assertIsNone(r["certified_limit"])
        def test_cross_grid_gate(self):
            for rem in (None,1,True,-1):
                with self.assertRaises(ValueError):
                    research_cross_bucket_grid(self.c,"standard",0,rem)
            r=research_cross_bucket_grid(self.c,"standard",0,0)
            self.assertEqual(r["grid_upper"],49050000)
            self.assertEqual(r["checked_count"],49049)
            self.assertGreaterEqual(r["last_passing_grid_point"],research_grid(self.c,"standard")["last_passing_grid_point"])
            self.assertIsNone(r["certified_limit"])
        def test_cross_scope(self):
            for rem in (None,1,999,True):
                with self.assertRaises(ValueError):
                    research_cross_bucket_trial(self.c,2000,"standard",0,rem)
            for d in (1999,2001,True,50000000):
                with self.assertRaises(ValueError):
                    research_cross_bucket_trial(self.c,d,"standard",0,0)
        def test_reject(self):
            from dataclasses import replace
            for c in (replace(self.c,year=2027),replace(self.c,total_income=25000000),
                      replace(self.c,total_income=200000001),replace(self.c,resident_ordinary=3200000),
                      replace(self.c,standard_conditions_confirmed=False),
                      replace(self.c,personal_difference=-1),replace(self.c,national_ordinary=3500001)):
                with self.subTest(c=c),self.assertRaises(ValueError):
                    benchmark(c,2000)
            for d in (1999,3502001,True):
                with self.subTest(d=d),self.assertRaises(ValueError):
                    benchmark(self.c,d)
    unittest.main()
