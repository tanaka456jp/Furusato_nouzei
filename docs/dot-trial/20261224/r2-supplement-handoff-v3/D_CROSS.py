from automatic_slip_reference import make_automatic_reference as auto
from bulk_salary_only import evaluate_page as direct
from copy import deepcopy
from collections import Counter
import itertools,json
def make(y,g,acc,fam,life,quake):
 a=(min(g,10000000)-8500000+9)//10 if acc else 0
 income=g-1950000-a
 basic=(580000 if y==2025 else 620000) if income>6550000 else (630000 if y==2025 else 670000)
 f=dict(salary_gross=g,salary_reference=income,basic_reference=basic,social_insurance=1076123)
 other=0
 if fam=='special': f['dependent_special_count']=1;other=630000
 elif fam=='child': f['under16_count']=1
 if acc:f['income_adjustment']=a
 if life:f.update(life_new=life,life_deduction_reference=life)
 if quake:f['earthquake_deduction_reference']=quake
 deduct=f['social_insurance']+basic+life+quake+other;taxable=(income-deduct)//1000*1000
 for bound,r,off in ((1950000,5,0),(3300000,10,97500),(6950000,20,427500),(9000000,23,636000),(18000000,33,1536000),(40000000,40,2796000)):
  if taxable<=bound:break
 f.update(deductions_reference=deduct,income_tax_withheld=max(0,taxable*r//100-off)*1021//100000*100)
 return dict(year=y,format='STRUCTURED_JSON',fields=f,warnings=[],municipality_hint={'class':'STANDARD'})
tally=Counter(); fail=[]; changed=[]
for y,g,(acc,fam),(life,quake) in itertools.product((2025,2026),(8501231,9732109,10000217),((True,'child'),(True,'special'),(False,'none')),((4851,0),(7183,743),(0,0))):
 e=make(y,g,acc,fam,life,quake)
 pred=auto(e,y)
 ld=1076123+430000+life+(quake+1)//2+(450000 if fam=='special' else 0)
 case=(y,g,acc,fam,life,quake)
 def chk(name,ok,got):
  tally[name]+=1
  if not ok:fail.append((case,name,got))
 chk('supported-auto',pred.get('status')=='AUTO_REFERENCE' and pred['salary_income']==e['fields']['salary_reference'] and pred['report_trace']['R_RESIDENT_DEDUCTIONS']==ld,pred)
 e0=deepcopy(e)
 e0['fields'].update(old_long_premium_reference=0,special_relative_count=0,special_relative_deduction_reference=0,life_deduction_reference=life)
 chk('neutral-combination',auto(e0,y)==pred,auto(e0,y))
 for k,v in (('life_deduction_reference',life+1),('old_long_premium_reference',73),('special_relative_count',1),('special_relative_deduction_reference',1),('life_deduction_reference',False),('old_long_premium_reference',False),('special_relative_count',0.0),('special_relative_deduction_reference',None)):
  ex=deepcopy(e0);ex['fields'][k]=v;res=auto(ex,y)
  reason=('SALARY_ADJUSTMENT_FAMILY_REVIEW' if acc and k.startswith('special_relative') else 'MORTGAGE_FAMILY_DEDUCTION_REVIEW' if k.startswith('special_relative') else 'MORTGAGE_EARTHQUAKE_REVIEW' if k.startswith('old_long') else 'MORTGAGE_LIFE_PREMIUM_REVIEW')
  chk('inconsistent-or-malformed',res=={'status':'HOLD','reason':reason},(k,v,res))
  if res.get('status')!='HOLD':changed.append([str(case),k,repr(v)])
 if not acc and not quake and not life:
  for k,v in (('old_long_premium_reference',73),('special_relative_count',1),('special_relative_deduction_reference',1),('old_long_premium_reference',0.0),('life_deduction_reference',False)):
   ee=deepcopy(e0);ee['fields'][k]=v;z=direct(4,ee);chk('direct-narrow',z['STATUS']=='HOLD' and z['REFERENCE_LIMIT']=='',(k,v,z))
 else:
  z=direct(4,e0)
  chk('direct-source-boundary',z['STATUS']==('HOLD' if acc or quake else 'PROVISIONAL'),z)
print(json.dumps(dict(cases=dict(tally),mismatches=len(fail),mismatch_groups=dict(Counter(x[1] for x in fail)),unsafe_status=len(changed)),ensure_ascii=False))

