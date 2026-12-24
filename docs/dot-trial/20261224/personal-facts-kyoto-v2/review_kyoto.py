"""Independent Kyoto R9 statutory non-taxability gates, synthetic reviewed facts."""
from pathlib import Path
import argparse,collections,hashlib,itertools,json,sys
from oracle import *
p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
sys.path.insert(0,str(a.candidate.resolve()/'tools'))
from research_kyoto_r9_levy_exemption import evaluate
counts=collections.Counter();bad=[];fail=0;expected_outcomes=collections.Counter()
def check(group,c,ok,r):
 global fail
 counts[group]+=1
 if not ok:
  fail+=1
  if len(bad)<40: bad.append((group,c,r))
def authority_ok(r):return r.get('authority')=='NONE' and r.get('resident_tax')==r.get('forest_environment_tax')==r.get('donation_limit')=='NOT_EVALUATED'
def no_numbers(r):return not any(k in r for k in ('per_capita_statutory_non_taxable','income_levy_statutory_non_taxable','per_capita_threshold','income_levy_threshold','ordinary_levy_amount'))
def levy(n=0,d=0,net=0,l=False,m=False,z=False,**kw):
 f=dict(resident_year=2027,municipality='KyotoCity',municipality_reviewed=True,subject_key='a'*32,count_reviewed=True,
       same_livelihood_spouse_count=n,dependent_count=d,prior_total_income_after_loss=net,jan1_life_assistance=l,jan1_minor=m,jan1_disabled=z)
 f.update(kw);return f
def pers(inc,state):
 d=dict(BASE_FACTS,assessment_date='2027-01-01',aggregate_income=inc)
 if state=='none':d.update(marital_status=MAR,children=[])
 elif state=='parent':d.update(marital_status=OTHER,children=[BASE_CHILD])
 elif state=='widow':d.update(marital_status=WID,children=[],female=True)
 elif state=='unknown-parent':d.update(marital_status=OTHER,children=[],children_complete=False)
 elif state=='unknown-widow':d.update(marital_status=WID,children=[],deemed_marriage=None,female=True)
 elif state=='missing':d.update(marital_status=MISS)
 else: raise ValueError('state')
 return d
# Independent threshold table computed by recurrence, not candidate function.
cap_by_headcount=[450000,1010000];levy_by_headcount=[450000,1120000]
for n in range(2,102):
 cap_by_headcount.append(cap_by_headcount[-1]+350000);levy_by_headcount.append(levy_by_headcount[-1]+350000)
def possible(p,f):
 a=p['aggregate_income'];net=f['prior_total_income_after_loss'];n=f['same_livelihood_spouse_count']+f['dependent_count']
 subjects=outcomes(p)
 public=cap_by_headcount[n];income=levy_by_headcount[n]
 poss=set()
 # Per-capita uses pre-loss aggregate; income levy uses post-loss total.
 for state,assist,minor,disabled in itertools.product(subjects,complete(f['jan1_life_assistance'],(True,False)),complete(f['jan1_minor'],(True,False)),complete(f['jan1_disabled'],(True,False))):
  gate=(assist or ((state!='none' or minor or disabled) and a<=1_350_000))
  poss.add((True,True) if gate else (a<=public,net<=income))
 cv={p[0] for p in poss};iv={p[1] for p in poss}
 return next(iter(cv)) if len(cv)==1 else None,next(iter(iv)) if len(iv)==1 else None,public,income
for spouse,dep in [(0,0),(0,1),(1,0),(1,1),(0,2),(1,2),(0,3),(0,100),(1,100)]:
 n=spouse+dep;c=cap_by_headcount[n];i=levy_by_headcount[n]
 cands=sorted({0,449999,450000,450001,1_349_999,1_350_000,1_350_001,5_000_000,5_000_001,c-1,c,c+1,i-1,i,i+1})
 for aggregate in cands:
  for net in [v for v in cands if v<=aggregate]:
   for state,l,m,z in itertools.product(('none','parent','widow','unknown-parent','unknown-widow'),(True,False,None),(True,False,None),(True,False,None)):
    pf=pers(aggregate,state);lf=levy(spouse,dep,net,l,m,z);expected=possible(pf,lf)
    x=evaluate(personal_exemption_facts=pf,levy_facts=lf)
    actual=(x.get('per_capita_statutory_non_taxable'),x.get('income_levy_statutory_non_taxable'),x.get('per_capita_threshold'),x.get('income_levy_threshold'))
    correct=(actual==expected and authority_ok(x) and x.get('ordinary_levy_amount')=='NOT_EVALUATED' and x.get('status')==('REFERENCE_CLASSIFIED' if None not in expected[:2] else 'HOLD_FACTS_INCOMPLETE'))
    expected_outcomes[str(expected[:2])]+=1
    check('independent_levy_brackets',[spouse,dep,aggregate,net,state,l,m,z],correct,x)
# All 102 headcounts at exact independent threshold with none of the special conditions.
for spouse in (0,1):
 for dep in range(101):
  n=spouse+dep
  for cdelta,idelta in itertools.product((-1,0,1),repeat=2):
   aggregate=max(cap_by_headcount[n]+cdelta,levy_by_headcount[n]+idelta)
   net=levy_by_headcount[n]+idelta
   if n==0:net=min(net,aggregate)
   pf=pers(aggregate,'none');lf=levy(spouse,dep,net=net)
   x=evaluate(personal_exemption_facts=pf,levy_facts=lf)
   expect=possible(pf,lf)
   actual=(x.get('per_capita_statutory_non_taxable'),x.get('income_levy_statutory_non_taxable'),x.get('per_capita_threshold'),x.get('income_levy_threshold'))
   check('all_headcounts',[spouse,dep,cdelta,idelta],actual==expect and authority_ok(x),x)
pf=pers(1350000,'none');lf=levy(net=1_350_000)
for key in lf:
 f=dict(lf);del f[key];r=evaluate(personal_exemption_facts=pf,levy_facts=f)
 check('levy_missing',[key],r.get('status','').startswith('HOLD') and no_numbers(r) and authority_ok(r),r)
for key,vals in {
 'resident_year':[2026,2028,'2027',2027.0,True,None],
 'municipality':['OsakaCity','KyotoPrefecture','京都市',None,False,{},[]],
 'municipality_reviewed':[1,None,False,'true'],
 'count_reviewed':[1,None,False,'true'],
 'subject_key':['b'*32,'A'*32,None,1,{},[]],
 'same_livelihood_spouse_count':[2,-1,True,'1',1.0,None],
 'dependent_count':[101,-1,True,'1',1.0,None],
 'prior_total_income_after_loss':[-1,1_350_001,True,'0',0.0,None,{}],
 'jan1_life_assistance':[0,1,'false',{}],
 'jan1_minor':[0,1,'false',{}],
 'jan1_disabled':[0,1,'false',{}],
}.items():
 for v in vals:
  r=evaluate(personal_exemption_facts=pf,levy_facts=dict(lf,**{key:v}))
  check('levy_invalid',[key,str(v)],r.get('status','').startswith('HOLD') and no_numbers(r) and authority_ok(r),r)
for pchange in [dict(assessment_date='2026-12-31'),dict(facts_reviewed=False),dict(ordinary_resident=False),
 dict(marital_status=MISS),dict(aggregate_income=None),dict(aggregate_income=-1),dict(subject_key='b'*32),dict(children_complete='true'),dict(reviewed_parent_role='guessed')]:
 p=dict(pf,**pchange);r=evaluate(personal_exemption_facts=p,levy_facts=lf)
 check('linked_personal_invalid',pchange,r.get('status','').startswith('HOLD') and no_numbers(r) and authority_ok(r),r)
r=evaluate(personal_exemption_facts=pf,levy_facts=dict(lf,source_tax=0));check('no_source_tax_inference','extra source_tax',r.get('status','').startswith('HOLD') and no_numbers(r),r)
def pin(f):
 b=f.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
res=dict(observed='LIMITED_REVIEWED' if fail==0 else 'HOLD',cases=sum(counts.values()),groups=counts,
 expected_outcome_counts=expected_outcomes,failed_count=fail,failed_examples=bad,
 pins={f:pin(a.candidate/'tools'/f) for f in ('research_r8_personal_facts.py','research_kyoto_r9_levy_exemption.py')},
 official=['https://www.city.kyoto.lg.jp/gyozai/page/0000028121.html','https://www.city.kyoto.lg.jp/gyozai/page/0000354723.html'],
 scope='Kyoto City statutory non-taxability routes only, separately supplied synthetic income/status/count; false is not a taxable determination; no exemption threshold extrapolation to another locality or year; no assessment, actual tax, forest levy, donation capacity or Windows/Excel.')
a.out.write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n'); print(json.dumps({k:res[k] for k in ('observed','cases','failed_count','pins')},ensure_ascii=False))
