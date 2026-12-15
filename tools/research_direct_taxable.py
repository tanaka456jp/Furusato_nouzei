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
