"""Source-free salary-only research. Never substitute a fictitious withholding amount.
Uses the existing independently reviewed salary and resident-levy oracle.
Not a production donation ceiling; no user documents or identifiers.
"""
from fractions import Fraction
from pathlib import Path
from audit_withholding_reconciliation import progressive_income_tax
import sys
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, Alignment, PatternFill, Protection
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.workbook.properties import CalcProperties
from research_insurance_deductions import PREMIUM_KEYS,premium_deductions
from audit_salary_donation_limit import (
    independent_nta_fifth_table_salary_income, independent_salary_ceiling,
    verified_family_deductions,
)

# Annual special deductions: taxpayer income <=9m in this research scope.
SPOUSE_SPECIAL=((950000,380000,330000),(1000000,360000,330000),
    (1050000,310000,310000),(1100000,260000,260000),(1150000,210000,210000),
    (1200000,160000,160000),(1250000,110000,110000),(1300000,60000,60000),(1330000,30000,30000))
RELATIVE_SPECIAL=((850000,630000,450000),(900000,610000,450000),(950000,510000,450000),
    (1000000,410000,410000),(1050000,310000,310000),(1100000,210000,210000),
    (1150000,110000,110000),(1200000,60000,60000),(1230000,30000,30000))

def special_deduction(year,amount,table):
    threshold=580000 if year==2025 else 620000
    if type(amount) is not int or (amount!=0 and not threshold<amount<=table[-1][0]):
        raise ValueError("SPECIAL_FAMILY_INCOME_SCOPE")
    return (0,0) if amount==0 else next((n,r) for upper,n,r in table if amount<=upper)

def medical_deduction(income,net_paid):
    """Verified eligible expenses after compensation, netted per expense.
    Ordinary medical deduction only; self-medication is outside scope.
    """
    if any(type(v) is not int or not 0<=v<=100000000 for v in (income,net_paid)):
        raise ValueError("MEDICAL_SCOPE")
    return max(0,min(2000000,(net_paid*20-min(2000000,income))//20))

def _salary_components(year,gross,social,municipality,confirmed,*,spouse='none',general=0,special=0,elderly=0,cohabiting_elderly=0,under16=0,premiums=None,under23_eligible=False,spouse_special_income=0,relative_special_income=0,contributions=0,self_disability='none',net_medical=0,filing='one_stop'):
    if confirmed is not True or municipality not in ("standard","designated"):
        raise ValueError("CONDITIONS_UNCONFIRMED")
    if any(type(v) is not int for v in (year,gross,social)) or year not in (2025,2026) or not 0<=social<=gross<=8_500_000:
        raise ValueError("SALARY_SCOPE")
    income=independent_nta_fifth_table_salary_income(year,gross)
    if type(contributions) is not int or not 0<=contributions<=100000000 or self_disability not in ("none","ordinary","special"):
        raise ValueError("OTHER_DEDUCTION_SCOPE")
    medical=medical_deduction(income,net_medical)
    if filing not in ("one_stop","return") or (filing=="one_stop" and medical>0):
        raise ValueError("RETURN_REQUIRED_RESEARCH_HOLD")
    d=verified_family_deductions(year=year,salary_income=income,social_insurance=social,
        spouse=spouse,general=general,special=special,elderly=elderly,
        cohabiting_elderly=cohabiting_elderly,under16=under16)
    if spouse!="none" and spouse_special_income!=0:
        raise ValueError("SPOUSE_DOUBLE_COUNT")
    sn,sr=special_deduction(year,spouse_special_income,SPOUSE_SPECIAL)
    rn,rr=special_deduction(year,relative_special_income,RELATIVE_SPECIAL)
    # Neither special category adds statutory human deduction difference
    # or an ordinary dependent for the income levy exemption.
    d["national_deductions"]+=sn+rn
    d["resident_deductions"]+=sr+rr
    if under23_eligible is True and not (general or special or under16):
        raise ValueError("UNDER23_FAMILY_CONFIRMATION_CONFLICT")
    insurance=premium_deductions(year=year,premiums={k:0 for k in PREMIUM_KEYS} if premiums is None else premiums,
        distinct_contracts=True,under23_eligible=under23_eligible)
    # A verified under-16 or statutory special dependent is necessarily
    # under 23; an ordinary dependent alone does not establish age.
    if (year == 2026 and under23_eligible is False and (under16 or special)
            and premiums is not None and premiums["new_life"] > 0):
        raise ValueError("UNDER23_FAMILY_CONFIRMATION_CONFLICT")
    d["national_deductions"]+=insurance["national_life"]+insurance["national_earthquake"]
    d["resident_deductions"]+=insurance["resident_life"]+insurance["resident_earthquake"]
    dn,dr,dd={"none":(0,0,0),"ordinary":(270000,260000,10000),"special":(400000,300000,100000)}[self_disability]
    d["national_deductions"]+=contributions+dn+medical
    d["resident_deductions"]+=contributions+dr+medical
    d["personal_difference"]+=dd
    if self_disability!="none" and income<=1350000:
        raise ValueError("DISABILITY_EXEMPT_RESEARCH_HOLD")
    # Only individually confirmed eligible family categories; no other income,
    # special spouse/relative deductions, credits or withholding settlement.
    if d["resident_income_levy_exempt"] or income<=d["national_deductions"] or income<=d["resident_deductions"]:
        raise ValueError("NON_TAXABLE_OR_UNVERIFIED")
    r=independent_salary_ceiling(year=year,salary_income=income,
        resident_deductions=d["resident_deductions"],personal_difference=d["personal_difference"],municipality=municipality)
    return dict(salary_income=income,national_deductions=d["national_deductions"],
        resident_deductions=d["resident_deductions"],resident_taxable=r["resident_taxable_income"],
        resident_levy=r["resident_income_levy"],ratio_ppm=int(r["special_ratio"]*1000000),
        research_candidate=r["thousand_yen_reference"] if filing=="one_stop" else None,certified_limit=None,
        personal_difference=d["personal_difference"],medical_deduction=medical,**insurance)

def salary_case(year,gross,social,municipality,confirmed,**kw):
    if kw.get("filing","one_stop")!="one_stop":
        raise ValueError("RETURN_REQUIRED_RESEARCH_HOLD")
    return _salary_components(year,gross,social,municipality,confirmed,**kw)

def return_trial(year,gross,social,municipality,confirmed,donation,**kw):
    """Annual taxes, not withholding settlement. No housing or other credits.
    Thousand-yen grid only. Local special cap on rounded pre-credit parts
    follows the current research convention, not an official limit.
    """
    c=_salary_components(year,gross,social,municipality,confirmed,filing="return",**kw)
    income=c["salary_income"]
    n=(income-c["national_deductions"])//1000*1000
    r=c["resident_taxable"]
    if type(donation) is not int or donation<2000 or donation%1000 or donation*10>income*3 or donation-2000>n:
        raise ValueError("RETURN_TRIAL_SCOPE")
    x=donation-2000
    def tax(t):
        principal=progressive_income_tax(t)
        return principal+principal*21//1000
    national=tax(n)-tax(n-x)
    pd=c["personal_difference"]
    adj=min(Fraction(r,10),Fraction(min(pd,r) if r<=2000000 else max(50000,pd-r+2000000),20))
    levy=Fraction(r,10)-adj
    ratio=Fraction(c["ratio_ppm"],1000000)
    local=0
    for share in (Fraction(3,5),Fraction(2,5)) if municipality=="standard" else (Fraction(4,5),Fraction(1,5)):
        raw=levy*share
        before=int(raw//100)*100
        credit=Fraction(x,10)*share+min(x*ratio*share,Fraction(before,5))
        after=int(max(0,raw-credit)//100)*100
        local+=before-after
    return dict(national_saving=national,local_saving=local,cost=donation-national-local,
                medical_deduction=c["medical_deduction"],certified_limit=None)

def housing_allocation_study(year,gross,social,municipality,confirmed,donation,*,housing_possible,
                             resident_cap_before,resident_cap_after,caps_reviewed,**kw):
    """Component only: explicitly reviewed housing credit entitlement and
    independently calculated local transfer ceilings, before/after donation.
    Never computes the housing eligibility or local transfer ceiling itself.
    Never claims a total saving or donation ceiling.
    """
    if caps_reviewed is not True or any(type(v) is not int or not 0<=v<=100000000
            for v in (housing_possible,resident_cap_before,resident_cap_after)):
        raise ValueError("HOUSING_INPUT_UNVERIFIED")
    if housing_possible<=0 or not 0<=resident_cap_after<=resident_cap_before<=136500:
        raise ValueError("HOUSING_CAP_SCOPE")
    c=_salary_components(year,gross,social,municipality,confirmed,filing="return",**kw)
    # Reuse the ordinary return gate but not its no-housing saving.
    return_trial(year,gross,social,municipality,confirmed,donation,**kw)
    n=(c["salary_income"]-c["national_deductions"])//1000*1000
    def allocation(taxable,cap):
        principal=progressive_income_tax(taxable)
        used=min(principal,housing_possible)
        net=principal-used
        transfer=min(housing_possible-used,cap)
        return dict(principal=principal,national_used=used,national_after_credit=net+net*21//1000,
                    resident_transfer=transfer,unused=housing_possible-used-transfer)
    before=allocation(n,resident_cap_before)
    after=allocation(n-donation+2000,resident_cap_after)
    return dict(before=before,after=after,
                national_saving=before["national_after_credit"]-after["national_after_credit"],
                additional_unused_housing=after["unused"]-before["unused"],
                local_saving=None,cost=None,certified_limit=None,release="HOLD")


def _local_housing_donation_parts(levy, ratio, municipality, transfer, x):
    """Exact rational intermediate amounts; retain return_trial rounding convention.
    Special cap uses pre-housing levy. Housing is applied before donation.
    No other tax credits, local exemption adjustments or municipality exceptions.
    """
    shares=(Fraction(3,5),Fraction(2,5)) if municipality=="standard" else (Fraction(4,5),Fraction(1,5))
    out=[]
    for share in shares:
        raw=levy*share
        base=int(raw//100)*100
        housing=min(raw,transfer*share)
        requested=Fraction(x,10)*share+min(x*ratio*share,Fraction(base,5))
        donation_used=min(raw-housing,requested)
        out.append(dict(levy_before_credits=base,housing_used=housing,
                        donation_requested=requested,donation_used=donation_used,
                        net=int((raw-housing-donation_used)//100)*100))
    return out

def housing_return_trial(year,gross,social,municipality,confirmed,donation,*,housing_possible,
                         resident_cap_before,resident_cap_after,caps_reviewed,**kw):
    """Restricted combined return research, never a certified donation limit.
    Reviewed transfer caps must include applicable basic-deduction adjustments.
    Preserve the existing thousand-yen grid and levy rounding convention.
    """
    if kw.get("relative_special_income",0):
        raise ValueError("RELATIVE_SPECIAL_ADJUSTMENT_REVIEW_REQUIRED")
    h=housing_allocation_study(year,gross,social,municipality,confirmed,donation,
        housing_possible=housing_possible,resident_cap_before=resident_cap_before,
        resident_cap_after=resident_cap_after,caps_reviewed=caps_reviewed,**kw)
    c=_salary_components(year,gross,social,municipality,confirmed,filing="return",**kw)
    r=c["resident_taxable"];pd=c["personal_difference"]
    adj=min(Fraction(r,10),Fraction(min(pd,r) if r<=2000000 else max(50000,pd-r+2000000),20))
    levy=Fraction(r,10)-adj
    ratio=Fraction(c["ratio_ppm"],1000000)
    before=_local_housing_donation_parts(levy,ratio,municipality,h["before"]["resident_transfer"],0)
    after=_local_housing_donation_parts(levy,ratio,municipality,h["after"]["resident_transfer"],donation-2000)
    local_before=sum(p["net"] for p in before)
    local_after=sum(p["net"] for p in after)
    local_saving=local_before-local_after
    def unused(stage,parts):
        return housing_possible-h[stage]["national_used"]-sum(p["housing_used"] for p in parts)
    return dict(national_saving=h["national_saving"],local_saving=local_saving,
                local_before=local_before,local_after=local_after,
                research_cost=donation-h["national_saving"]-local_saving,
                unused_housing_before=unused("before",before),
                unused_housing_after=unused("after",after),
                additional_unused_housing=unused("after",after)-unused("before",before),
                resident_parts_before=before,resident_parts_after=after,
                certified_limit=None,release="HOLD")


def reviewed_housing_transfer_cap(year, taxable, basic, move_year, acquisition, eligibility_reviewed):
    """Income year 2025/26; 2016+ occupancy only. Eligibility, entitlement,
    acquisition classification and applicable term independently reviewed.
    References: Ota ward housing credit reform and Kitakyushu housing credit.
    No basic deduction add-back for zero taxable income or 2026+ occupancy.
    """
    if eligibility_reviewed is not True or any(type(v) is not int for v in (year,taxable,basic,move_year)):
        raise ValueError("HOUSING_ELIGIBILITY_UNVERIFIED")
    if year not in (2025,2026) or not 2016<=move_year<=year or not 0<=taxable<=8500000 or taxable%1000 or not 480000<=basic<=1040000:
        raise ValueError("HOUSING_AUTO_CAP_SCOPE")
    if acquisition=="ordinary":
        rate,maximum=5,97500
    elif acquisition=="specified" and 2016<=move_year<=2021:
        rate,maximum=7,136500
    elif acquisition=="reviewed_2022_transition" and move_year==2022:
        rate,maximum=7,136500
    else:
        raise ValueError("HOUSING_ACQUISITION_UNVERIFIED")
    if taxable==0:
        return 0
    adjusted=taxable+(basic-480000 if move_year<=2025 else 0)
    return min(maximum,adjusted*rate//100)

def housing_auto_cap_trial(year,gross,social,municipality,confirmed,donation,*,housing_possible,
                           move_year,acquisition,eligibility_reviewed,**kw):
    """Derive both caps using the existing salary basic-deduction master.
    Acquisition and entitlement are inputs, not an eligibility determination.
    """
    if kw.get("relative_special_income",0):
        raise ValueError("RELATIVE_SPECIAL_ADJUSTMENT_REVIEW_REQUIRED")
    c=_salary_components(year,gross,social,municipality,confirmed,filing="return",**kw)
    return_trial(year,gross,social,municipality,confirmed,donation,**kw)
    n=(c["salary_income"]-c["national_deductions"])//1000*1000
    from audit_salary_donation_limit import BASIC
    basic=next(v for upper,v in BASIC[year] if c["salary_income"]<=upper)
    cap=lambda t: reviewed_housing_transfer_cap(year,t,basic,move_year,acquisition,eligibility_reviewed)
    before,after=cap(n),cap(n-donation+2000)
    result=housing_return_trial(year,gross,social,municipality,confirmed,donation,
        housing_possible=housing_possible,resident_cap_before=before,resident_cap_after=after,
        caps_reviewed=True,**kw)
    return dict(result,resident_cap_before=before,resident_cap_after=after,
                national_basic_deduction=basic,move_year=move_year,acquisition=acquisition)


def _largest_eligible_grid(upper, evaluate):
    """Search descending on the supported grid; never assume monotone cost.
    The first qualifying result proves all larger supported candidates failed.
    """
    if type(upper) is not int or not 2000<=upper<=3000000 or upper%1000:
        raise ValueError("HOUSING_SEARCH_SCOPE")
    evaluated=0
    for donation in range(upper,1999,-1000):
        q=evaluate(donation)
        evaluated+=1
        if q["research_cost"]<=2000:
            return donation,q,evaluated
    return None,None,evaluated

def housing_maximum_research(year,gross,social,municipality,confirmed,*,housing_possible,
                             move_year,acquisition,eligibility_reviewed,**kw):
    """Maximum on the existing return-trial thousand-yen grid, not a legal
    limit or a guarantee that all smaller donations are eligible.
    No tolerance above 2,000; no interpolation or exception swallowing.
    """
    c=_salary_components(year,gross,social,municipality,confirmed,filing="return",**kw)
    n=(c["salary_income"]-c["national_deductions"])//1000*1000
    upper=min(c["salary_income"]*3//10,n+2000)//1000*1000
    def evaluate(d):
        return housing_auto_cap_trial(year,gross,social,municipality,confirmed,d,
            housing_possible=housing_possible,move_year=move_year,acquisition=acquisition,
            eligibility_reviewed=eligibility_reviewed,**kw)
    # Validate eligibility and baseline before the search, even if no candidate.
    baseline=evaluate(2000)
    if baseline["research_cost"]!=2000:
        raise ValueError("HOUSING_SEARCH_BASELINE_MISMATCH")
    amount,trial,count=_largest_eligible_grid(upper,evaluate)
    if amount is None:
        raise ValueError("HOUSING_SEARCH_NO_CANDIDATE")
    next_trial=evaluate(amount+1000) if amount<upper else None
    if next_trial is not None and next_trial["research_cost"]<=2000:
        raise ValueError("HOUSING_SEARCH_INCONSISTENT")
    return dict(research_maximum=amount,research_cost=trial["research_cost"],
                next_grid_cost=None if next_trial is None else next_trial["research_cost"],
                search_upper=upper,grid_step=1000,evaluated=count,
                additional_unused_housing=trial["additional_unused_housing"],
                certified_limit=None,release="HOLD")


def _one_stop_housing_parts(levy,ratio,municipality,transfer,x):
    """Research convention: capped special credit times statutory extra ratio.
    Retains existing per-jurisdiction rounding, not production tax rounding.
    """
    if ratio not in tuple(Fraction(v,1000000) for v in (900000,848950,797900,695800,665170,563070)):
        raise ValueError("ONE_STOP_RATIO_SCOPE")
    shares=(Fraction(3,5),Fraction(2,5)) if municipality=="standard" else (Fraction(4,5),Fraction(1,5))
    parts=[]
    for share in shares:
        raw=levy*share
        base=int(raw//100)*100
        housing=min(raw,transfer*share)
        special=min(x*ratio*share,Fraction(base,5))
        extra=special*(Fraction(9,10)-ratio)/ratio
        requested=Fraction(x,10)*share+special+extra
        used=min(raw-housing,requested)
        parts.append(dict(housing_used=housing,special=special,one_stop_extra=extra,
                          donation_requested=requested,donation_used=used,
                          net=int((raw-housing-used)//100)*100))
    return parts

def housing_filing_comparison(year,gross,social,municipality,confirmed,donation,*,
                              housing_possible,move_year,acquisition,eligibility_reviewed,
                              recipient_count,filing_required,other_return_planned,
                              one_stop_application_confirmed,**kw):
    """Compare identical deductions only; do not advise abandoning another
    deduction or required filing. No result for unconfirmed filing eligibility.
    """
    if (type(recipient_count) is not int or not 1<=recipient_count<=1788 or
        any(type(v) is not bool for v in (filing_required,other_return_planned,one_stop_application_confirmed))):
        raise ValueError("FILING_STATUS_UNVERIFIED")
    returned=housing_auto_cap_trial(year,gross,social,municipality,confirmed,donation,
        housing_possible=housing_possible,move_year=move_year,acquisition=acquisition,
        eligibility_reviewed=eligibility_reviewed,**kw)
    reasons=[]
    if filing_required:reasons.append("RETURN_REQUIRED")
    if other_return_planned:reasons.append("OTHER_RETURN_PLANNED")
    if recipient_count>5:reasons.append("MORE_THAN_FIVE_RECIPIENTS")
    if move_year==year:reasons.append("INITIAL_HOUSING_RETURN")
    if kw.get("net_medical",0)>0:reasons.append("MEDICAL_REVIEW")
    if not one_stop_application_confirmed:reasons.append("APPLICATION_UNCONFIRMED")
    result=dict(return_research_cost=returned["research_cost"],one_stop_research_cost=None,
                difference=None,comparison=None,one_stop_blockers=reasons,
                certified_limit=None,release="HOLD")
    if reasons:return result
    c=_salary_components(year,gross,social,municipality,confirmed,filing="one_stop",**kw)
    r=c["resident_taxable"];pd=c["personal_difference"]
    adj=min(Fraction(r,10),Fraction(min(pd,r) if r<=2000000 else max(50000,pd-r+2000000),20))
    levy=Fraction(r,10)-adj
    ratio=Fraction(c["ratio_ppm"],1000000)
    n=(c["salary_income"]-c["national_deductions"])//1000*1000
    transfer=min(max(0,housing_possible-progressive_income_tax(n)),returned["resident_cap_before"])
    before=_one_stop_housing_parts(levy,ratio,municipality,transfer,0)
    after=_one_stop_housing_parts(levy,ratio,municipality,transfer,donation-2000)
    saving=sum(p["net"] for p in before)-sum(p["net"] for p in after)
    cost=donation-saving
    delta=returned["research_cost"]-cost
    return dict(result,one_stop_research_cost=cost,one_stop_national_saving=0,
                one_stop_local_saving=saving,difference=delta,
                comparison="ONE_STOP_LOWER" if delta>0 else "RETURN_LOWER" if delta<0 else "EQUAL",
                one_stop_parts=after)


def build_housing_sheet(wb):
    """Separate gated formula-only research page; reuse salary inputs.
    No production ceiling and no automatic housing eligibility determination.
    """
    h=wb.create_sheet("住宅併用・研究")
    h.sheet_view.showGridLines=False
    h.freeze_panes="B5"
    for col,width in (("A",39),("B",29),("C",29)):
        h.column_dimensions[col].width=width
    def bar(row,label):
        h.merge_cells(start_row=row,start_column=1,end_row=row,end_column=3)
        c=h.cell(row,1,label);c.fill=PatternFill("solid",fgColor="163A56")
        c.font=Font(name="Yu Gothic",bold=True,size=13,color="FFFFFF")
        c.alignment=Alignment(vertical="center",indent=1);h.row_dimensions[row].height=29
    def note(row,label):
        h.merge_cells(start_row=row,start_column=1,end_row=row,end_column=3)
        h.cell(row,1,label).alignment=Alignment(wrap_text=True,vertical="center")
        h.row_dimensions[row].height=36
    def input_cell(row,label,value,choices=None,maximum=100000000):
        h.cell(row,1,label);c=h.cell(row,2,value)
        c.fill=PatternFill("solid",fgColor="E2F2FF");c.protection=Protection(locked=False)
        c.alignment=Alignment(horizontal="right");c.number_format="#,##0" if not choices else "General"
        dv=DataValidation(type="list",formula1='"'+','.join(choices)+'"') if choices else DataValidation(type="whole",operator="between",formula1=0,formula2=maximum)
        dv.allow_blank=False;dv.showErrorMessage=True;dv.errorStyle="stop";h.add_data_validation(dv);dv.add(c)
    src="'給与年収・研究'!"
    bar(1,"住宅ローン控除 × ふるさと納税 | 研究専用 HOLD")
    note(2,"先に「給与年収・研究」で給与・所得控除・確定申告・任意寄附額を入力。既存シートの結果は住宅控除なしの参考値です。架空入力のみ。")
    bar(3,"01 住宅ローン控除の確認")
    input_cell(4,"住宅借入金等特別控除可能額（円）",None)
    input_cell(5,"居住開始年（西暦）",None,maximum=2026)
    input_cell(6,"取得区分","未確認",("未確認","通常","特定取得等","令和4年経過措置"))
    input_cell(7,"資格・期間・取得区分の確認","未確認",("未確認","照合済"))
    h["B5"].number_format="0"
    h["A8"]="判定"
    gate=f'AND({src}B64="研究試算可能",N({src}D23)=0,ISNUMBER(B4),B4>0,B4<=100000000,MOD(B4,1)=0,ISNUMBER(B5),MOD(B5,1)=0,B5>=2016,B5<={src}B4,B7="照合済",OR(B6="通常",AND(B6="特定取得等",B5<=2021),AND(B6="令和4年経過措置",B5=2022)))'
    h["B8"]=f'=IFERROR(IF({gate},"研究試算可能","入力待ち・対象外"),"入力エラー")'
    note(9,"控除可能額は実際の所得税控除額と異なります。適用資格・取得区分・控除期間は別途確認。特定親族特別控除との併用は研究対象外。")
    bar(10,"02 寄附前後の税額比較")
    h["B11"]="寄附前";h["C11"]="寄附後"
    labels={12:"所得税課税所得",13:"住宅控除前の所得税",14:"住民税移行上限",15:"所得税住宅控除適用額",16:"所得税・復興税（控除後）",17:"住民税住宅控除移行候補",18:"住民税住宅控除実適用額",19:"住民税所得割（控除後）",20:"住宅控除未消化額"}
    for row,label in labels.items():h.cell(row,1,label)
    def calc(col,row,expr):
        c=h[f"{col}{row}"];c.value=f'=IF(B8="研究試算可能",{expr},"")'
        c.number_format="#,##0";c.fill=PatternFill("solid",fgColor="EAF3EA")
    for col,taxable,principal,x in (("B",f"{src}B70",f"{src}B71","0"),("C",f"{src}B70-{src}B63+2000",f"{src}B72",f"({src}B63-2000)")):
        calc(col,12,taxable);calc(col,13,principal)
        adjusted=f'({col}12+IF(B5<=2025,MAX(0,{src}B26-480000),0))'
        calc(col,14,f'IF({col}12=0,0,IF(B6="通常",MIN(97500,INT({adjusted}*5/100)),MIN(136500,INT({adjusted}*7/100))))')
        calc(col,15,f"MIN({col}13,B4)")
        net=f"({col}13-{col}15)"
        calc(col,16,f"{net}+INT({net}*21/1000)")
        calc(col,17,f"MIN(B4-{col}15,{col}14)")
        for offset,share in ((0,f'IF({src}B7="標準市町村",3,4)/5'),(1,f'IF({src}B7="標準市町村",2,1)/5')):
            raw=f"(({src}B28/10-{src}B29)*({share}))"
            housing=f"MIN({raw},{col}17*({share}))"
            requested=f"({x}/10*({share})+MIN({x}*{src}B31/1000000*({share}),INT({raw}/100)*20))"
            calc(col,32+offset,housing)
            calc(col,34+offset,f"INT(MAX(0,{raw}-{col}{32+offset}-{requested})/100)*100")
        calc(col,18,f"SUM({col}32:{col}33)")
        calc(col,19,f"SUM({col}34:{col}35)")
        calc(col,20,f"B4-{col}15-{col}18")
    bar(22,"03 研究結果（正式限度額ではありません）")
    for row,label,expr in ((23,"所得税・復興税込軽減額","B16-C16"),(24,"住民税軽減額","B19-C19"),(25,"住宅控除未消化の増加額","C20-B20"),(26,"寄附額",f"{src}B63"),(27,"研究上の実質自己負担額","B26-B23-B24")):
        h.cell(row,1,label);calc("B",row,expr)
    h["B27"].font=Font(name="Yu Gothic",bold=True,size=16,color="163A56")
    h.row_dimensions[27].height=31
    h["A28"]="正式限度額";h["B28"]="未提供（研究専用）"
    note(29,"端数処理は既存研究規約を使用。比較額は確定申告の任意寄附額のみ。最大額探索・申告方法比較は下欄。")
    for row in range(32,36):h.row_dimensions[row].hidden=True

    bar(37,"04 申告方法の比較（研究）")
    input_cell(38,"寄附先自治体数",None,maximum=1788)
    input_cell(39,"確定申告義務","未確認",("未確認","あり","なし"))
    input_cell(40,"他の確定申告予定","未確認",("未確認","あり","なし"))
    input_cell(41,"ワンストップ申請条件","未確認",("未確認","照合済"))
    h["A42"]="比較可否"
    h["B42"]=f'=IFERROR(IF(AND(B8="研究試算可能",ISNUMBER(B38),MOD(B38,1)=0,B38>=1,B38<=5,B39="なし",B40="なし",B41="照合済",B5<{src}B4,N({src}B53)=0),"比較可能","比較対象外・未確認"),"入力エラー")'
    for offset,share in ((0,f'IF({src}B7="標準市町村",3,4)/5'),(1,f'IF({src}B7="標準市町村",2,1)/5')):
        raw=f"(({src}B28/10-{src}B29)*({share}))"
        ratio=f"({src}B31/1000000)"
        x=f"({src}B63-2000)"
        special=f"MIN({x}*{ratio}*({share}),INT({raw}/100)*20)"
        requested=f"({x}/10*({share})+{special}*0.9/{ratio})"
        h.cell(50+offset,2,f'=IF(B42="比較可能",INT(MAX(0,{raw}-B{32+offset}-{requested})/100)*100,"")')
        h.row_dimensions[50+offset].hidden=True
    for row,label,expr in ((43,"確定申告の自己負担額","B27"),(44,"ワンストップの自己負担額","B26-B19+SUM(B50:B51)"),(45,"自己負担額の差（確定申告－特例）","B43-B44")):
        h.cell(row,1,label)
        c=h.cell(row,2,f'=IF(B42="比較可能",{expr},"")')
        c.number_format="#,##0";c.fill=PatternFill("solid",fgColor="EAF3EA")
    h["A46"]="比較結果"
    h["B46"]='=IF(B42="比較可能",IF(B45>0,"ワンストップが低額",IF(B45<0,"確定申告が低額","同額")),"")'
    note(47,"同一所得控除条件の研究比較。初年度・医療費・申告義務等がある場合は比較しません。正式な申告方法の推奨ではありません。")

    bar(53,"05 最大寄附額探索（確定申告・研究）")
    h["A54"]="探索上限（1,000円単位）"
    h["B54"]=f'=IF(B8="研究試算可能",INT(MIN({src}B25*3/10,{src}B70+2000)/1000)*1000,"")'
    h["A55"]="研究上の最大寄附額"
    h["B55"]='=IFERROR(IF(AND(B8="研究試算可能",K65=2000,COUNT(K65:K3063)=B54/1000-1),MAX(L65:L3063),""),"")'
    h["A56"]="最大額での自己負担額"
    h["B56"]='=IFERROR(IF(ISNUMBER(B55),INDEX(K65:K3063,MATCH(B55,D65:D3063,0)),""),"")'
    h["A57"]="次の1,000円での自己負担額"
    h["B57"]='=IFERROR(IF(AND(ISNUMBER(B55),B55<B54),INDEX(K65:K3063,MATCH(B55+1000,D65:D3063,0)),""),"")'
    note(58,"全候補を照合する1,000円刻みの研究探索。最大額以下の全額が適格とは限りません。正式限度額ではありません。")
    for row in range(54,58):
        h[f"B{row}"].number_format="#,##0"
    for row in range(65,3064):
        d=f"D{row}";t=f"E{row}";p=f"F{row}";u=f"G{row}";v=f"H{row}"
        h[d]=f'=IF(B8="研究試算可能",IF({(row-63)*1000}<=B54,{(row-63)*1000},""),"")'
        def grid(col,expr):
            h[f"{col}{row}"]=f'=IF(ISNUMBER({d}),{expr},"")'
        grid("E",f"B12-{d}+2000")
        grid("F",f"IF({t}<=1950000,{t}*5/100,IF({t}<=3300000,{t}*10/100-97500,IF({t}<=6950000,{t}*20/100-427500,{t}*23/100-636000)))")
        grid("G",f"MAX(0,{p}-B4)")
        adjusted=f'({t}+IF(B5<=2025,MAX(0,{src}B26-480000),0))'
        grid("H",f'IF({t}=0,0,MIN(MAX(0,B4-{p}),IF(B6="通常",MIN(97500,INT({adjusted}*5/100)),MIN(136500,INT({adjusted}*7/100)))))')
        for col,share in (("I",f'IF({src}B7="標準市町村",3,4)/5'),("J",f'IF({src}B7="標準市町村",2,1)/5')):
            raw=f"(({src}B28/10-{src}B29)*({share}))"
            requested=f"(({d}-2000)/10*({share})+MIN(({d}-2000)*{src}B31/1000000*({share}),INT({raw}/100)*20))"
            grid(col,f"INT(MAX(0,{raw}-MIN({raw},{v}*({share}))-{requested})/100)*100")
        grid("K",f"{d}-B16+{u}+INT({u}*21/1000)-B19+I{row}+J{row}")
        grid("L",f"IF(K{row}<=2000,{d},0)")
    for col in "DEFGHIJKL":h.column_dimensions[col].hidden=True
    h.protection.sheet=True;h.print_area="A1:C58"

def add_sheets(wb):
    """Append the validated salary and housing research sheets to a review workbook."""
    if any(name in wb.sheetnames for name in ("給与年収・研究", "住宅併用・研究")):
        raise ValueError("RESEARCH_SHEET_COLLISION")
    s=wb.create_sheet("給与年収・研究")
    s.sheet_view.showGridLines=False
    s.column_dimensions["A"].width=39
    s.column_dimensions["B"].width=29
    s.column_dimensions["C"].width=33
    s.column_dimensions["D"].width=19
    def bar(row,text):
        s.merge_cells(start_row=row,start_column=1,end_row=row,end_column=4)
        c=s.cell(row,1,text);c.font=Font(name="Yu Gothic",bold=True,size=14,color="FFFFFF")
        c.fill=PatternFill("solid",fgColor="163A56");c.alignment=Alignment(vertical="center",indent=1)
        s.row_dimensions[row].height=30
    def note(row,text):
        s.merge_cells(start_row=row,start_column=1,end_row=row,end_column=4)
        s.cell(row,1,text).alignment=Alignment(wrap_text=True,vertical="center")
        s.row_dimensions[row].height=45
    def inp(row,label,value=None,choices=None,maximum=8500000):
        s.cell(row,1,label);c=s.cell(row,2,value)
        c.fill=PatternFill("solid",fgColor="E2F2FF");c.protection=Protection(locked=False)
        c.alignment=Alignment(horizontal="right")
        dv=DataValidation(type="list",formula1='"'+','.join(choices)+'"') if choices else DataValidation(type="whole",operator="between",formula1=0,formula2=maximum)
        dv.allow_blank=True;dv.showErrorMessage=True;dv.errorStyle="stop"
        s.add_data_validation(dv);dv.add(c)
        if not choices:c.number_format='#,##0'
    bar(1,"② 給与年収から試算 | 研究専用 HOLD")
    note(2,"源泉徴収票・源泉徴収税額は不要。単一給与・社会保険料・基礎控除・確認済みの家族・保険料控除・ワンストップ特例の限定研究。架空入力のみ。")
    inp(4,"所得年",2026,maximum=2026)
    inp(5,"年間給与収入（円）")
    inp(6,"年間社会保険料（円）")
    inp(7,"課税自治体","未選択",("未選択","標準市町村","標準指定都市"))
    inp(8,"研究条件確認","未確認",("未確認","照合済"))
    for row,label in ((4,"控除対象配偶者（確認済み）"),(5,"一般扶養（人数）"),(6,"特定扶養（人数）"),(7,"老人扶養（人数）"),(8,"同居老親等（人数）"),(9,"16歳未満（人数）")):
        s.cell(row,3,label)
        c=s.cell(row,4,"なし" if row==4 else 0)
        c.fill=PatternFill("solid",fgColor="E2F2FF");c.protection=Protection(locked=False)
        dv=DataValidation(type="list",formula1='"なし,一般,老人"') if row==4 else DataValidation(type="whole",operator="between",formula1=0,formula2=30)
        dv.allow_blank=row!=4;dv.showErrorMessage=True;dv.errorStyle="stop"
        s.add_data_validation(dv);dv.add(c)
    note(10,"家族は法定要件を確認済みの人数のみ。区分間重複不可。特別控除とその他控除は下欄へ。家族の障害者・住宅・他所得・他寄附・特例は対象外。給与850万円以下。")
    bar(11,"入力判定と研究結果")
    for row,label in enumerate(("新生命保険料","旧生命保険料","介護医療保険料","新個人年金保険料","旧個人年金保険料","地震保険料","旧長期損害保険料"),13):
        s.cell(row,3,label+"（支払額）")
        c=s.cell(row,4,0);c.number_format='#,##0'
        c.fill=PatternFill("solid",fgColor="E2F2FF");c.protection=Protection(locked=False)
        dv=DataValidation(type="whole",operator="between",formula1=0,formula2=1000000000,allow_blank=True,showErrorMessage=True)
        s.add_data_validation(dv);dv.add(c)
    s["C20"]="令和8年・23歳未満扶養特例"
    s["D20"]="未確認"
    s["D20"].fill=PatternFill("solid",fgColor="E2F2FF");s["D20"].protection=Protection(locked=False)
    dv=DataValidation(type="list",formula1='"未確認,対象外,対象"',showErrorMessage=True)
    s.add_data_validation(dv);dv.add(s["D20"])
    s["A12"]="入力状態"
    s["B12"]='=IFERROR(IF(AND(ISNUMBER(B4),OR(B4=2025,B4=2026),COUNT(B5:B6)=2,B5>=0,B5<=8500000,B6>=0,B6<=B5,MOD(B5,1)=0,MOD(B6,1)=0,OR(B7="標準市町村",B7="標準指定都市"),B8="照合済",OR(D4="なし",D4="一般",D4="老人"),COUNT(D5:D9)=COUNTA(D5:D9),MIN(D5:D9)>=0,MAX(D5:D9)<=30,SUM(D5:D9)<=30,SUMPRODUCT(--(IFERROR(MOD(D5:D9,1),0)<>0))=0,COUNT(D13:D19)=COUNTA(D13:D19),MIN(D13:D19)>=0,MAX(D13:D19)<=1000000000,SUMPRODUCT(--(IFERROR(MOD(D13:D19,1),0)<>0))=0,OR(D20="未確認",D20="対象外",D20="対象"),IF(B4=2026,AND(OR(D20="対象外",D20="対象",SUM(D13:D14)=0),OR(D20<>"対象",SUM(D5:D6,D9)>0),OR(N(D13)=0,SUM(D6,D9)=0,D20="対象")),D20<>"対象"),COUNT(D22:D23)=COUNTA(D22:D23),OR(N(D22)=0,AND(D4="なし",D22>IF(B4=2025,580000,620000),D22<=1330000,MOD(D22,1)=0)),OR(N(D23)=0,AND(D23>IF(B4=2025,580000,620000),D23<=1230000,MOD(D23,1)=0)),OR(B51="なし",B51="一般",B51="特別"),COUNT(B52:B53)=2,MIN(B52:B53)>=0,MAX(B52:B53)<=100000000,MOD(B52,1)=0,MOD(B53,1)=0,OR(B54="ワンストップ",B54="確定申告"),ISNUMBER(B56),OR(B54="確定申告",B56=0)),IF(AND(B25>B35,OR(B51="なし",B25>1350000),B25>B26+B6+B32+B36+B38+B58+B56,B25>430000+B6+B33+B37+B39+B59+B56,B28>0,B30>0),"研究試算可能","非課税等・研究対象外"),"条件未確認・入力待ち"),"入力エラー")'
    s["B61"]=s["B12"].value
    s["B12"]='=IF(B54="ワンストップ",B61,"確定申告は下欄の研究試算")'
    s.row_dimensions[61].hidden=True
    s["A13"]="給与所得";s["A14"]="所得税の所得控除";s["A15"]="住民税の所得控除"
    s["A16"]="住民税の課税所得";s["A17"]="調整控除後所得割";s["A18"]="特例控除割合"
    s["A19"]="研究上の千円刻み候補";s["A20"]="正式限度額"
    for row,expr in ((13,"B25"),(14,"B26+B6+B32+B36+B38+B58"),(15,"430000+B6+B33+B37+B39+B59"),(16,"B28"),(17,"B30"),(18,"B31/1000000"),(19,"INT(MIN(2000+B30/5*1000000/B31,B25*3/10)/1000)*1000")):
        s[f"B{row}"]=f'=IF(B12="研究試算可能",{expr},"")'
        s[f"B{row}"].number_format='0.000%' if row==18 else '#,##0'
        s[f"B{row}"].fill=PatternFill("solid",fgColor="EAF3EA")
    s["B20"]="未提供（研究専用）"
    note(21,"保険は支払額・契約区分・重複なし・23歳未満扶養特例を確認。研究候補は正式限度額・自己負担2,000円を保証しません。")
    for row,label,maximum in ((22,"配偶者特別・合計所得",1330000),(23,"特定親族特別・合計所得（1人）",1230000)):
        s.cell(row,3,label)
        c=s.cell(row,4,0);c.number_format='#,##0'
        c.fill=PatternFill("solid",fgColor="E2F2FF");c.protection=Protection(locked=False)
        dv=DataValidation(type="whole",operator="between",formula1=0,formula2=maximum,allow_blank=True,showErrorMessage=True)
        s.add_data_validation(dv);dv.add(c)
        s.row_dimensions[row].height=28
    s["A22"]="特別控除：該当なしは0円"
    s["A23"]="年齢・生計・重複なしを確認済み"
    bar(50,"その他控除・申告方法（研究）")
    inp(51,"本人障害者区分","なし",("なし","一般","特別"))
    inp(52,"小規模企業共済等掛金（円）",0,maximum=100000000)
    inp(53,"医療費・補填後の適格支払額（円）",0,maximum=100000000)
    inp(54,"申告方法","ワンストップ",("ワンストップ","確定申告"))
    note(55,"掛金は社会保険料と重複させない。医療費は給付対象ごとに補填額を控除済みの合計。医療費控除を受ける場合は確定申告が必要。")
    s["A56"]="通常医療費控除額（部品計算）"
    s["B56"]='=IFERROR(IF(AND(ISNUMBER(B4),OR(B4=2025,B4=2026),ISNUMBER(B5),B5>=0,B5<=8500000,MOD(B5,1)=0,ISNUMBER(B53),B53>=0,B53<=100000000,MOD(B53,1)=0,B8="照合済"),MAX(0,MIN(2000000,INT(B53-MIN(100000,B25/20)))),""),"")'
    s["B56"].number_format='#,##0'
    s["A57"]="医療費・申告方法の判定"
    s["B57"]='=IF(OR(B54="確定申告",AND(ISNUMBER(B56),B56>0)),"確定申告は下欄の任意寄附額研究",IF(B54="ワンストップ","ワンストップ研究範囲","未確認・HOLD"))'
    s["B57"].alignment=Alignment(wrap_text=True)
    s.row_dimensions[57].height=32
    bar(24,"計算根拠（研究・出力判定前）")
    s["A25"]="給与所得"
    band="IF(B5<3600000,INT(B5/4000)*2800-80000,INT(B5/4000)*3200-440000)"
    upper=f'IF(B5<6600000,{band},INT(B5*9/10)-1100000)'
    s["B25"]=f'=IF(B4=2025,IF(B5<651000,0,IF(B5<1900000,B5-650000,{upper})),IF(B5<741000,0,IF(B5<2191000,B5-740000,IF(B5<2193000,1451000,IF(B5<2196000,1453000,IF(B5<2200000,1456000,{upper}))))))'
    s["A26"]="所得税基礎控除"
    s["B26"]='=IF(B4=2025,IF(B25<=1320000,950000,IF(B25<=3360000,880000,IF(B25<=4890000,680000,IF(B25<=6550000,630000,580000)))),IF(B25<=4890000,1040000,IF(B25<=6550000,670000,620000)))'
    s["A28"]="住民税課税所得";s["B28"]='=MAX(0,INT((B25-B6-430000-B33-B37-B39-B59-B56)/1000)*1000)'
    s["A29"]="調整控除";s["B29"]='=MIN(B28/10,IF(B28<=2000000,MIN(B34,B28),MAX(50000,B34-B28+2000000))/20)'
    s["A30"]="市県民税所得割";s["B30"]='=INT((B28/10-B29)*IF(B7="標準市町村",3,4)/500)*100+INT((B28/10-B29)*IF(B7="標準市町村",2,1)/500)*100'
    s["A31"]="特例割合百万倍";s["B31"]='=IF(B28-B34-MAX(0,B26-480000)<0,900000,IF(B28-B34-MAX(0,B26-480000)<=1950000,848950,IF(B28-B34-MAX(0,B26-480000)<=3300000,797900,IF(B28-B34-MAX(0,B26-480000)<=6950000,695800,665170))))'
    s["A32"]="家族控除・国税";s["B32"]='=IF(D4="一般",380000,IF(D4="老人",480000,0))+D5*380000+D6*630000+D7*480000+D8*580000+B45+B47'
    s["A33"]="家族控除・住民税";s["B33"]='=IF(D4="一般",330000,IF(D4="老人",380000,0))+D5*330000+D6*450000+D7*380000+D8*450000+B46+B48'
    s["A34"]="法定人的控除差";s["B34"]='=50000+IF(D4="一般",50000,IF(D4="老人",100000,0))+D5*50000+D6*180000+D7*100000+D8*130000+B60'
    s["A35"]="所得割非課税基準";s["B35"]='=IF(SUM(D5:D9)+IF(D4="なし",0,1)=0,450000,350000*(1+SUM(D5:D9)+IF(D4="なし",0,1))+420000)'
    def premium_formula(cell,bounds,values):
        a,b,c=bounds;x,y,z=values
        return f"IF({cell}<={a},N({cell}),IF({cell}<={b},ROUNDUP({cell}/2+{x},0),IF({cell}<={c},ROUNDUP({cell}/4+{y},0),{z})))"
    def life_category(new,old,cap,oldpaid):
        return f"IF({oldpaid}>60000,MAX({new},{old}),MAX({new},{old},MIN({new}+{old},{cap})))"
    for resident,col in ((False,"C"),(True,"D")):
        nb,nv=((12000,32000,56000),(6000,14000,28000)) if resident else ((20000,40000,80000),(10000,20000,40000))
        ob,ov=((15000,40000,70000),(7500,17500,35000)) if resident else ((25000,50000,100000),(12500,25000,50000))
        cap="28000" if resident else "40000"
        enhanced='AND(B4=2026,D20="対象")'
        gen=premium_formula("D13",nb,nv)
        if not resident:gen=f"IF({enhanced},{premium_formula('D13',(30000,60000,120000),(15000,30000,60000))},{gen})"
        for row,expr in ((40,gen),(41,premium_formula("D14",ob,ov)),(42,premium_formula("D15",nb,nv)),(43,premium_formula("D16",nb,nv)),(44,premium_formula("D17",ob,ov))):
            s[f"{col}{row}"]="="+expr
        general=life_category(col+"40",col+"41",cap,"D14")
        if not resident:
            general=f"IF({enhanced},MIN(60000,{col}40+{col}41),{general})"
        pension=life_category(col+"43",col+"44",cap,"D17")
        s[f"B{37 if resident else 36}"]=f"=MIN({general}+{col}42+{pension},{70000 if resident else 120000})"
        old_long="IF(D19<=5000,N(D19),IF(D19<=15000,ROUNDUP(D19/2+2500,0),10000))" if resident else "IF(D19<=10000,N(D19),IF(D19<=20000,ROUNDUP(D19/2+5000,0),15000))"
        earthquake="MIN(ROUNDUP(D18/2,0),25000)" if resident else "MIN(N(D18),50000)"
        s[f"B{39 if resident else 38}"]=f"=MIN({earthquake}+{old_long},{25000 if resident else 50000})"
    for row,label in ((36,"生命保険料控除・国税"),(37,"生命保険料控除・住民税"),(38,"地震保険料控除・国税"),(39,"地震保険料控除・住民税")):s[f"A{row}"]=label
    def special_formula(cell,table,index):
        expr="0"
        for entry in reversed(table):
            expr=f"IF({cell}<={entry[0]},{entry[index]},{expr})"
        return f'=IF(N({cell})=0,0,{expr})'
    for row,cell,table,index in ((45,"D22",SPOUSE_SPECIAL,1),(46,"D22",SPOUSE_SPECIAL,2),(47,"D23",RELATIVE_SPECIAL,1),(48,"D23",RELATIVE_SPECIAL,2)):
        s[f"B{row}"]=special_formula(cell,table,index)
    for row in range(24,49):s.row_dimensions[row].hidden=True
    s["B58"]='=N(B52)+IF(B51="一般",270000,IF(B51="特別",400000,0))'
    s["B59"]='=N(B52)+IF(B51="一般",260000,IF(B51="特別",300000,0))'
    s["B60"]='=IF(B51="一般",10000,IF(B51="特別",100000,0))'
    for row in (58,59,60):s.row_dimensions[row].hidden=True
    bar(62,"確定申告・任意寄附額（住宅ローン控除なし）")
    inp(63,"寄附額（千円刻み）",maximum=2550000)
    s["A64"]="研究試算状態"
    s["B64"]='=IFERROR(IF(AND(B54="確定申告",B61="研究試算可能",ISNUMBER(B63),B63>=2000,MOD(B63,1000)=0,B63*10<=B25*3,B63-2000<=B70),"研究試算可能","対象外・入力待ち"),"入力エラー")'
    def principal(t):
        return f"IF({t}<=1950000,{t}*5/100,IF({t}<=3300000,{t}*10/100-97500,IF({t}<=6950000,{t}*20/100-427500,{t}*23/100-636000)))"
    s["B70"]='=MAX(0,INT((B25-B26-B6-B32-B36-B38-B58-B56)/1000)*1000)'
    s["B71"]='=IF(B64="研究試算可能",'+principal("B70")+',"")'
    s["B72"]='=IF(B64="研究試算可能",'+principal("(B70-B63+2000)")+',"")'
    s["B73"]='=IF(B64="研究試算可能",IF(B7="標準市町村",3,4),"")'
    for row,share in ((74,"B73"),(75,"(5-B73)")):
        gross=f"((B28/10-B29)*{share}/5)"
        before=f"(INT({gross}/100)*100)"
        credit=f"((B63-2000)/10*{share}/5+MIN((B63-2000)*B31/1000000*{share}/5,{before}/5))"
        s[f"B{row}"]=f'=IF(B64="研究試算可能",{before}-INT(MAX(0,{gross}-{credit})/100)*100,"")'
    for row,label,expr in ((65,"所得税・復興税込軽減額","B71+INT(B71*21/1000)-B72-INT(B72*21/1000)"),
        (66,"住民税軽減額","B74+B75"),(67,"研究上の自己負担額","B63-B65-B66")):
        s[f"A{row}"]=label;s[f"B{row}"]=f'=IF(B64="研究試算可能",{expr},"")'
        s[f"B{row}"].number_format='#,##0'
    note(68,"住宅ローン等の税額控除なし・単一給与・他寄附なし。千円刻みの任意額のみ。正式限度額は未提供。")
    for row in range(70,76):s.row_dimensions[row].hidden=True
    s.protection.sheet=True;s.print_area="A1:D68"
    build_housing_sheet(wb)
    return s, wb["住宅併用・研究"]

def build(path):
    wb=Workbook()
    wb.remove(wb.active)
    add_sheets(wb)
    wb.calculation=CalcProperties(calcMode="auto",fullCalcOnLoad=True)
    wb.save(path)

def self_test(path):
    import unittest
    class Check(unittest.TestCase):
        def test_verified_oracle(self):
            for y in (2025,2026):
                for g,s in ((2191000,220000),(3600000,460000),(6600000,900000),(8500000,1200000)):
                    for m in ("standard","designated"):
                        r=salary_case(y,g,s,m,True)
                        self.assertEqual(r["salary_income"],independent_nta_fifth_table_salary_income(y,g))
                        self.assertIsNone(r["certified_limit"])
                        self.assertGreater(r["resident_levy"],0)
        def test_family_categories(self):
            for year in (2025,2026):
                for muni in ("standard","designated"):
                    for family in (dict(spouse="ordinary"),dict(spouse="elderly"),dict(general=1,special=1),dict(elderly=1,cohabiting_elderly=1),dict(under16=2)):
                        r=salary_case(year,8100000,930000,muni,True,**family)
                        self.assertIsNone(r["certified_limit"])
                        self.assertGreater(r["resident_levy"],0)
            with self.assertRaises(ValueError):
                salary_case(2026,2400000,150000,"standard",True,under16=5)
            with self.assertRaises(ValueError):
                salary_case(2026,8100000,930000,"standard",True,general=31)
        def test_source_free_premiums(self):
            paid={k:0 for k in PREMIUM_KEYS};paid.update(new_life=73123,care=23579,earthquake=12345)
            for y,enhanced in ((2025,False),(2026,False),(2026,True)):
                r=salary_case(y,7128000,831000,"standard",True,premiums=paid,under23_eligible=enhanced,under16=1 if enhanced else 0)
                self.assertEqual(r["national_life"],(70071 if enhanced else 60071))
            with self.assertRaises(ValueError):
                salary_case(2026,7128000,831000,"standard",True,premiums=paid,under23_eligible=True)
        def test_special_family_boundaries(self):
            for y,threshold in ((2025,580000),(2026,620000)):
                for table in (SPOUSE_SPECIAL,RELATIVE_SPECIAL):
                    self.assertEqual(special_deduction(y,threshold+1,table),table[0][1:])
                    for index,(upper,n,r) in enumerate(table):
                        self.assertEqual(special_deduction(y,upper,table),(n,r))
                        if index+1<len(table):
                            self.assertEqual(special_deduction(y,upper+1,table),table[index+1][1:])
                    for bad in (threshold,table[-1][0]+1,True,-1):
                        with self.assertRaises(ValueError):special_deduction(y,bad,table)
                base=salary_case(y,8152000,915000,"standard",True)
                both=salary_case(y,8152000,915000,"standard",True,spouse_special_income=threshold+1,relative_special_income=850000)
                self.assertEqual(both["national_deductions"]-base["national_deductions"],1010000)
                self.assertEqual(both["resident_deductions"]-base["resident_deductions"],780000)
                with self.assertRaises(ValueError):
                    salary_case(y,8152000,915000,"standard",True,spouse="ordinary",spouse_special_income=threshold+1)
        def test_other_and_medical(self):
            base=salary_case(2026,7856000,876000,"standard",True)
            extra=salary_case(2026,7856000,876000,"standard",True,contributions=144000,self_disability="special")
            self.assertEqual(extra["national_deductions"]-base["national_deductions"],544000)
            self.assertEqual(extra["resident_deductions"]-base["resident_deductions"],444000)
            for inc,net,expected in ((1500000,75000,0),(1500000,75001,1),(2100000,100001,1),(2100000,3000000,2000000)):
                self.assertEqual(medical_deduction(inc,net),expected)
            for kw in (dict(net_medical=120000),dict(filing="return"),dict(contributions=-1)):
                with self.assertRaises(ValueError):salary_case(2026,7856000,876000,"standard",True,**kw)
        def test_return_trial(self):
            for y in (2025,2026):
                for m in ("standard","designated"):
                    base=return_trial(y,7348000,862000,m,True,2000,net_medical=183457)
                    self.assertEqual((base["national_saving"],base["local_saving"],base["cost"]),(0,0,2000))
                    r=return_trial(y,7348000,862000,m,True,103000,net_medical=183457)
                    self.assertEqual(r["medical_deduction"],83457)
                    self.assertGreater(r["national_saving"],0)
                    self.assertGreater(r["local_saving"],0)
                    self.assertIsNone(r["certified_limit"])
            for d in (1999,2500,4000000,True):
                with self.assertRaises(ValueError):return_trial(2026,7348000,862000,"standard",True,d)




        def test_housing_filing_comparison(self):
            ratio=Fraction(7979,10000)
            for m in ("standard","designated"):
                parts=_one_stop_housing_parts(Fraction(100000),ratio,m,0,100000)
                self.assertEqual(sum(p["special"] for p in parts),20000)
                self.assertEqual(sum(p["one_stop_extra"] for p in parts),20000*Fraction(1021,7979))
                parts=_one_stop_housing_parts(Fraction(100000),ratio,m,100000,100000)
                self.assertEqual(sum(p["donation_used"] for p in parts),0)
                args=(2026,5000000,750000,m,True,103000)
                opts=dict(housing_possible=300000,move_year=2024,acquisition="ordinary",
                    eligibility_reviewed=True,recipient_count=5,filing_required=False,
                    other_return_planned=False,one_stop_application_confirmed=True)
                q=housing_filing_comparison(*args,**opts)
                self.assertEqual(q["one_stop_national_saving"],0)
                self.assertEqual(q["one_stop_research_cost"],103000-q["one_stop_local_saving"])
                self.assertEqual(q["difference"],q["return_research_cost"]-q["one_stop_research_cost"])
                self.assertIsNone(q["certified_limit"])
                for patch,reason in ((dict(recipient_count=6),"MORE_THAN_FIVE_RECIPIENTS"),
                    (dict(filing_required=True),"RETURN_REQUIRED"),
                    (dict(other_return_planned=True),"OTHER_RETURN_PLANNED"),
                    (dict(move_year=2026),"INITIAL_HOUSING_RETURN"),
                    (dict(net_medical=200000),"MEDICAL_REVIEW"),
                    (dict(one_stop_application_confirmed=False),"APPLICATION_UNCONFIRMED")):
                    q=housing_filing_comparison(*args,**dict(opts,**patch))
                    self.assertIn(reason,q["one_stop_blockers"])
                    self.assertIsNone(q["one_stop_research_cost"])
                    self.assertIsNone(q["comparison"])
                with self.assertRaises(ValueError):
                    housing_filing_comparison(*args,**dict(opts,filing_required=None))
        def test_housing_maximum_grid(self):
            # Discontinuous cost: a failed middle point must not hide
            # a higher passing point. Strictly reject 2,001.
            costs={2000:2000,3000:1999,4000:2001,5000:2000,6000:2001}
            seen=[]
            def evaluate(d):
                seen.append(d)
                return dict(research_cost=costs[d])
            a,q,count=_largest_eligible_grid(6000,evaluate)
            self.assertEqual((a,q["research_cost"],count),(5000,2000,2))
            self.assertEqual(seen,[6000,5000])
            self.assertEqual(_largest_eligible_grid(2000,lambda d:dict(research_cost=2001)),(None,None,1))
            for invalid in (1000,2500,3001000,True):
                with self.assertRaises(ValueError):
                    _largest_eligible_grid(invalid,evaluate)
            for municipality in ("standard","designated"):
                args=(2026,3000000,400000,municipality,True)
                opts=dict(housing_possible=200000,move_year=2024,acquisition="ordinary",eligibility_reviewed=True)
                q=housing_maximum_research(*args,**opts)
                # Independent traversal order over the entire supported grid.
                passing=[d for d in range(2000,q["search_upper"]+1,1000)
                    if housing_auto_cap_trial(*args,d,**opts)["research_cost"]<=2000]
                self.assertEqual(q["research_maximum"],max(passing))
                self.assertLessEqual(q["research_cost"],2000)
                self.assertIsNone(q["certified_limit"])
                self.assertEqual(q["release"],"HOLD")
                if q["next_grid_cost"] is not None:
                    self.assertGreater(q["next_grid_cost"],2000)
                with self.assertRaises(ValueError):
                    housing_maximum_research(*args,**dict(opts,eligibility_reviewed=False))
        def test_housing_auto_cap(self):
            cap=reviewed_housing_transfer_cap
            cases=((2025,1000000,880000,2024,"ordinary",70000),
                   (2026,1000000,1040000,2025,"ordinary",78000),
                   (2026,1000000,1040000,2026,"ordinary",50000),
                   (2025,1000000,880000,2021,"specified",98000),
                   (2025,1000000,880000,2022,"reviewed_2022_transition",98000),
                   (2025,3000000,630000,2021,"specified",136500),
                   (2026,3000000,670000,2026,"ordinary",97500),
                   (2026,0,1040000,2025,"ordinary",0),
                   (2026,1950000,1040000,2026,"ordinary",97500),
                   (2026,1949000,1040000,2026,"ordinary",97450))
            for y,t,b,m,a,expected in cases:
                self.assertEqual(cap(y,t,b,m,a,True),expected)
            for args in ((2026,1000000,1040000,2022,"specified",True),
                         (2026,1000000,1040000,2023,"reviewed_2022_transition",True),
                         (2025,1000000,880000,2026,"ordinary",True),
                         (2025,1000000,880000,2015,"ordinary",True),
                         (2025,1000000,880000,2024,"ordinary",False),
                         (2025,1000001,880000,2024,"ordinary",True),
                         (2026,1000000,1040000,2024,"unknown",True)):
                with self.assertRaises(ValueError):cap(*args)
            for m in ("standard","designated"):
                opts=dict(housing_possible=600000,move_year=2024,acquisition="ordinary",eligibility_reviewed=True)
                q=housing_auto_cap_trial(2026,5000000,750000,m,True,103000,**opts)
                self.assertGreaterEqual(q["resident_cap_before"],q["resident_cap_after"])
                self.assertEqual(q["research_cost"],103000-q["national_saving"]-q["local_saving"])
                self.assertIsNone(q["certified_limit"])
                self.assertEqual(q["release"],"HOLD")
                with self.assertRaises(ValueError):
                    housing_auto_cap_trial(2026,5000000,750000,m,True,103000,**dict(opts,eligibility_reviewed=False))
        def test_housing_combined_local_parts(self):
            for m in ("standard","designated"):
                levy=Fraction(100000)
                ratio=Fraction(7979,10000)
                for transfer,expected_net,expected_donation in ((0,70000,30000),(50000,20000,30000),(90000,0,10000),(150000,0,0)):
                    parts=_local_housing_donation_parts(levy,ratio,m,transfer,100000)
                    self.assertEqual(sum(p["net"] for p in parts),expected_net)
                    self.assertEqual(sum(p["donation_used"] for p in parts),expected_donation)
                    self.assertEqual(sum(p["housing_used"] for p in parts),min(transfer,100000))
                for credit in (10000,210000,600000):
                    args=(2026,7348000,862000,m,True,103000)
                    opts=dict(housing_possible=credit,resident_cap_before=97500,resident_cap_after=92500,caps_reviewed=True)
                    q=housing_return_trial(*args,**opts)
                    self.assertEqual(q["research_cost"],103000-q["national_saving"]-q["local_saving"])
                    self.assertEqual(q["local_saving"],q["local_before"]-q["local_after"])
                    self.assertGreaterEqual(q["additional_unused_housing"],0)
                    self.assertIsNone(q["certified_limit"])
                    self.assertEqual(q["release"],"HOLD")
                    if credit==10000:
                        plain=return_trial(*args)
                        self.assertEqual(q["research_cost"],plain["cost"])
                with self.assertRaises(ValueError):
                    housing_return_trial(*args,**dict(opts,caps_reviewed=False))
                with self.assertRaises(ValueError):
                    housing_return_trial(*args,**opts,relative_special_income=800000)
                q=housing_return_trial(2026,7348000,862000,m,True,2000,
                    housing_possible=600000,resident_cap_before=97500,resident_cap_after=97500,caps_reviewed=True)
                self.assertEqual(q["research_cost"],2000)
                self.assertEqual(q["additional_unused_housing"],0)
        def test_housing_allocation_component(self):
            for m in ("standard","designated"):
                for credit in (10000,210000,600000):
                    q=housing_allocation_study(2026,7348000,862000,m,True,103000,
                          housing_possible=credit,resident_cap_before=97500,resident_cap_after=92500,caps_reviewed=True)
                    for stage in ("before","after"):
                        v=q[stage]
                        self.assertEqual(v["national_used"]+v["resident_transfer"]+v["unused"],credit)
                    self.assertGreaterEqual(q["additional_unused_housing"],0)
                    self.assertIsNone(q["cost"])
                    self.assertIsNone(q["certified_limit"])
            for before,after,reviewed in ((97500,92500,False),(92500,97500,True),(136501,92500,True)):
                with self.assertRaises(ValueError):
                    housing_allocation_study(2026,7348000,862000,"standard",True,103000,
                         housing_possible=210000,resident_cap_before=before,resident_cap_after=after,caps_reviewed=reviewed)
        def test_gate(self):
            for args in ((2026,500000,0,"standard",True),(2026,9000000,0,"standard",True),(2026,5000000,0,"unknown",True),(2026,5000000,0,"standard",False),(2026,5000000,5000000,"standard",True),(2026,5000000,True,"standard",True)):
                with self.assertRaises(ValueError):salary_case(*args)
        def test_structure(self):
            b=load_workbook(path);s=b.active
            self.assertEqual(b.sheetnames,["給与年収・研究","住宅併用・研究"])
            h=b["住宅併用・研究"]
            self.assertEqual(h["B28"].value,"未提供（研究専用）")
            self.assertTrue(h.protection.sheet)
            self.assertEqual(len(h.data_validations.dataValidation),8)
            self.assertTrue(all(not h[f"B{i}"].protection.locked for i in range(4,8)))
            self.assertTrue(all(h[f"B{i}"].protection.locked for i in range(23,28)))
            self.assertIn("B64",h["B8"].value)
            self.assertIn("B26-B23-B24",h["B27"].value)
            self.assertIsNone(h["B4"].value)
            self.assertIsNone(h["B5"].value)
            self.assertEqual(s["B20"].value,"未提供（研究専用）")
            self.assertEqual(len(s.data_validations.dataValidation),26)
            self.assertIn("COUNT(D13:D19)=COUNTA(D13:D19)",s["B61"].value)
            self.assertIn("B37-B39",s["B28"].value)
            self.assertIn("B25>B35",s["B61"].value)
            self.assertIn("B34",s["B29"].value)
            self.assertIn("B34",s["B31"].value)
            self.assertTrue(all(not s[f"D{i}"].protection.locked for i in range(4,10)))
            for row in range(13,20):
                self.assertTrue(s[f"B{row}"].value.startswith('=IF(B12="研究試算可能",'))
                self.assertTrue(s[f"B{row}"].protection.locked)
            self.assertIsNone(s["B5"].value);self.assertIsNone(s["B6"].value)
            self.assertFalse(b._external_links)
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Check))
    if not result.wasSuccessful():raise SystemExit(1)
    print("SOURCE_FREE_SALARY_RESEARCH_STRUCTURE_PASS; real Excel not tested")

if __name__=="__main__":
    path=Path(sys.argv[1])
    if path.exists():raise SystemExit("OUTPUT_EXISTS")
    build(path);self_test(path)
