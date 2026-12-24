"""Independent synthetic R8 salary / Kyoto R9 component crosscheck.
Numerics independently derived from NTA 1410/1199/2260/2662 and Kyoto 28121/28135/28147/354723/28159.
No original slips, no tax-return or donation eligibility."""
import copy,hashlib,sys,json
from pathlib import Path
from decimal import Decimal as D, ROUND_FLOOR
from collections import Counter
src=Path(__file__).resolve().parent.parent/'furu-personal-facts-20261224'/'tools'
sys.path.insert(0,str(src))
from research_r8_personal_salary_check import check
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
deps=['research_r8_personal_salary_check.py','test_research_r8_personal_salary_check.py','research_r8_personal_facts.py','research_r8_personal_relief.py','research_kyoto_r9_levy_exemption.py','audit_salary_donation_limit.py','audit_withholding_reconciliation.py']
pins={n:blob(src/n) for n in deps}
assert pins['research_r8_personal_salary_check.py']=='7615a584714e3318863960b86807cf51c3ce25d4' and pins['test_research_r8_personal_salary_check.py']=='1bc08cba2012272fffb77e737f4847664af08e85'
def floor(x,n=1):return int((D(x)/D(n)).to_integral_value(rounding=ROUND_FLOOR))*n
def salary(g):
    if g<=740999:return 0
    if g<=2190999:return g-740000
    if g<=2192999:return 1451000
    if g<=2195999:return 1453000
    if g<=2199999:return 1456000
    if g<3600000:return int(floor(D(g)/4,1000)*D('2.8')-80000)
    if g<6600000:return int(floor(D(g)/4,1000)*D('3.2')-440000)
    if g<8500000:return floor(D(g)*D('.9')-1100000)
    return g-1950000
def basic(income):
    return 1040000 if income<=4890000 else 670000 if income<=6550000 else 620000
# Direct quick-rate table, unlike production's marginal-slice implementation.
def national_tax(t):
    table=[(1949999,'0.05',0),(3299999,'0.10',97500),(6949999,'0.20',427500),(8999999,'0.23',636000),(17999999,'0.33',1536000),(39999999,'0.40',2796000),(10**15,'0.45',4796000)]
    _,rate,ded=next(x for x in table if t<=x[0]);return floor((D(t)*D(rate)-ded)*D('1.021'),100)
def local(t,kind,role,exempt):
    if exempt:return (0,0)
    # Statutory personal differences, not apparent NI minus local deductions.
    diff=50000+({'widow':10000,'none':0}.get(kind,10000 if role=='father' else 50000))
    basis=min(t,diff) if t<=2000000 else max(50000,diff-(t-2000000))
    # Kyoto separately rounds final municipal and prefectural assessed income levy.
    return (floor(max(0,D(t)*D('.08')-D(basis)*D('.04')),100),
            floor(max(0,D(t)*D('.02')-D(basis)*D('.01')),100))
C={'salary_only_ordinary_year_end':True,'all_deductions_reviewed_no_others':True,'no_other_credits_or_local_reductions':True,'under16_counts_reviewed_no_other_ordinary_dependents':True,'same_subject_source_reviewed':True}
def fixture(g,social,case,under16,jan1_change=False,minor=False,assistance=False):
    i=salary(g);b=basic(i)
    # Cases express legally reviewed personal facts, not guesses from amounts.
    kind=('none' if i>5000000 or case=='none' else 'widow' if case in ('widow','divorced') else 'single_parent')
    role={'father':'father','mother':'mother'}.get(case)
    female=case in ('widow','mother','divorced')
    marriage='divorced_husband' if case=='divorced' else 'widowed_husband' if case=='widow' else 'married' if case=='none' and under16 else 'unmarried_other'
    ch=[dict(is_child=True,same_livelihood=True,aggregate_after_loss=620000,claimed_elsewhere=False)] if case in ('father','mother') else []
    n=dict(assessment_date='2026-12-31',ordinary_resident=True,facts_reviewed=True,aggregate_income=i,marital_status=marriage,female=female,deemed_marriage=False,has_confirmed_dependent=bool(under16),children_complete=True,children=ch,subject_key='f'*32,reviewed_parent_role=role)
    e=copy.deepcopy(n);e['assessment_date']='2027-01-01'
    if jan1_change:e['marital_status']='married'
    nd=b+social+{'none':0,'widow':270000,'single_parent':350000}[kind]
    rd=430000+social+{'none':0,'widow':260000,'single_parent':300000}[kind]
    nt=floor(max(0,i-nd),1000);rt=floor(max(0,i-rd),1000)
    wt=national_tax(nt)
    threshold=450000 if not under16 else 350000*(1+under16)+420000
    waived=bool(assistance or i<=threshold or (i<=1350000 and (minor or (kind!='none' and not jan1_change))))
    parts=local(rt,kind,role,waived)
    source=dict(subject_key='f'*32,source_year=2026,salary_gross=g,salary_reference=i,deductions_reference=nd,income_tax_withheld=wt,social_insurance=social,basic_reference=b,under16_count=under16,income_adjustment=0)
    l=dict(resident_year=2027,municipality='KyotoCity',municipality_reviewed=True,subject_key='f'*32,count_reviewed=True,same_livelihood_spouse_count=0,dependent_count=under16,prior_total_income_after_loss=i,jan1_life_assistance=assistance,jan1_minor=minor,jan1_disabled=False)
    expect=dict(status='REFERENCE_CROSSCHECK_ONLY',authority='NONE',donation_limit='NOT_EVALUATED',salary_income=i,national_deductions=nd,national_taxable=nt,year_end_tax=wt,source_tax='MATCH',resident_deductions=rd,resident_taxable=rt,resident_income_levy_parts=parts,resident_income_levy=sum(parts),statutory_income_levy_non_taxable=waived,filing_or_one_stop_tax_credit='NOT_EVALUATED')
    return dict(source=source,reviewed_checks=dict(C),national=n,resident=copy.deepcopy(n),exemption=e,levy_facts=l),expect
# Gross boundaries mapped from published fifth table, child/statutory exemption,
# 1k taxable truncations, national basic deduction 4.89m cliff, rates, 8.5m endpoint.
grosses=set((0,450000,500000,1190000,1360000,1500000,1860000,2090000,2180000,2260000,2300000,3077000,5000000,5800000,6250000,6800000,7300000,7600000))
for center in (741000,1190000,1710000,1860000,2090000,2191000,2193000,2196000,2200000,2204000,3600000,3604000,6600000,6600001,6800000,6772000,6776000,6777000,6888000,6889000,8500000):
    grosses.update(g for g in (center-1,center,center+1) if 0<=g<=8500000)
# Basic cliff and personal income 5m thresholds in high salary table.
for center in (6655556,6777778):
    grosses.update(range(center-3,center+4))
count=Counter();errors=[];examples=[]
for g in sorted(grosses):
    i=salary(g)
    for case,dep in [('none',0),('none',1),('none',2),('none',3),('widow',0),('widow',2),('divorced',1),('father',1),('father',2),('mother',1),('mother',3)]:
        # social-insurance range including boundaries around taxable flooring
        amounts={0,min(g,180000),min(g,200000),min(g,430001),min(g,700000)}
        for target in (0,1000,2000000,2001000,1950000,3300000):
            for deduction in (430000+({'none':0,'widow':260000,'divorced':260000,'father':300000,'mother':300000}[case]),basic(i)+({'none':0,'widow':270000,'divorced':270000,'father':350000,'mother':350000}[case])):
                if i>5000000 and case!='none':continue
                x=i-deduction-target
                if 0<=x<=g:amounts.update(y for y in (x-1,x,x+1) if 0<=y<=g)
        for social in amounts:
            for change in (False,True) if case!='none' and g in (2090000,2090001,2180000) else (False,):
                k,want=fixture(g,social,case,dep,jan1_change=change);before=copy.deepcopy(k)
                got=check(**k)
                assert k==before
                count['numeric']+=1
                if got!=want:
                    if len(errors)<10:errors.append(dict(gross=g,social=social,case=case,under16=dep,change=change,got=got,want=want))
                    count['mismatch']+=1
                if got['status']=='REFERENCE_CROSSCHECK_ONLY' and got['year_end_tax']==0 and got['resident_income_levy']>0:count['zero_national_positive_resident']+=1
# Reviewed input and subject/amount boundaries; preserve HOLD/no tax outputs.
base,_=fixture(2260000,130000,'mother',1)
invalid=[]
def bad(section,key,v):
    x=copy.deepcopy(base);x[section][key]=v;return x
for k in C:
    for v in (None,False,1,'yes'):invalid.append(bad('reviewed_checks',k,v))
for key in ('salary_gross','salary_reference','deductions_reference','income_tax_withheld','social_insurance','basic_reference','under16_count','income_adjustment','source_year'):
    for v in (None,True,-1,[],'100'):invalid.append(bad('source',key,v))
for key in ('salary_reference','deductions_reference','income_tax_withheld','basic_reference','income_adjustment'):
    invalid.append(bad('source',key,base['source'][key]+1))
for section in ('national','resident','exemption','levy_facts','source'):invalid.append(bad(section,'subject_key','d'*32))
for section in ('national','resident','exemption'):
    for key,v in [('facts_reviewed',False),('ordinary_resident',False),('assessment_date','2026-12-30'),('aggregate_income',1)]:invalid.append(bad(section,key,v))
for key,v in [('municipality','Other'),('municipality_reviewed',False),('count_reviewed',False),('dependent_count',2),('same_livelihood_spouse_count',1),('prior_total_income_after_loss',0),('jan1_disabled',True)]:invalid.append(bad('levy_facts',key,v))
for k in invalid:
    got=check(**k);count['rejection']+=1
    assert got['status']=='HOLD' and got['authority']=='NONE' and 'resident_income_levy' not in got and got['donation_limit']=='NOT_EVALUATED',got
# Explicit single-parent statutory child threshold, unknown family/evidence,
# separately reviewed Jan1 exemption and unaffected ordinary resident figures.
for g in (1190000,1190001,1350000,1500000,2090000,2090001,2260000):
    for minor,assistance in ((True,False),(False,True),(True,True)):
        for category,dep in (('none',0),('widow',0),('mother',1)):
            k,want=fixture(g,min(180000,g),category,dep,minor=minor,assistance=assistance)
            got=check(**k)
            assert got==want,(g,minor,assistance,category,got,want)
            count['jan1_exemption_numeric']+=1
for section in ('national','resident'):
    for v in (False,None):
        got=check(**bad(section,'has_confirmed_dependent',v))
        assert got['status']=='HOLD' and 'resident_income_levy' not in got
        count['dependent_fact_rejection']+=1
for changes in ({'aggregate_after_loss':620001},{'claimed_elsewhere':True},{'same_livelihood':False},{'aggregate_after_loss':None}):
    k=copy.deepcopy(base);k['national']['children'][0].update(changes);k['resident']['children'][0].update(changes)
    got=check(**k)
    assert got['status']=='HOLD' and 'resident_income_levy' not in got
    count['family_fact_rejection']+=1
for section,key,value in (('resident','reviewed_parent_role',None),('source','under16_count',0),('levy_facts','prior_total_income_after_loss',1),('source','salary_gross',8500001)):
    got=check(**bad(section,key,value));assert got['status']=='HOLD'
    count['additional_scope_rejection']+=1

# Known reviewed-fact inconsistency should never be normalized solely because
# the numeric deductions or tax happened to coincide.
gap=[]
for section in ('national','resident'):
    k=bad(section,'has_confirmed_dependent',False);got=check(**k)
    if got['status']!='HOLD':gap.append({'section':section,'dependent_count':1,'reviewed_has_confirmed_dependent':False,'observed':got['status']})
for section in ('national','resident'):
    k,_=fixture(1500000,200000,'none',0)
    k[section]['has_confirmed_dependent']=True;got=check(**k)
    if got['status']!='HOLD':gap.append({'section':section,'dependent_count':0,'reviewed_has_confirmed_dependent':True,'observed':got['status']})
for args in ((1500000,200000,'none',0),(2090000,40000,'widow',0),(2090001,40000,'widow',0),(2260000,130000,'mother',1),(2260000,130000,'father',1)):
    a,want=fixture(*args);examples.append(dict(gross=args[0],social=args[1],case=args[2],national=want['year_end_tax'],resident=want['resident_income_levy'],actual=check(**a)))
print(json.dumps(dict(pins=pins,counts=dict(count),errors=errors,dependent_fact_conflicts_accepted=gap,examples=examples,scope='Synthetic salary-only/no other deductions/credits, official numeric model; no documents/UI/real donation limit',verdict='HOLD' if errors or gap else 'LIMITED_REVIEWED'),indent=2,ensure_ascii=False))
