"""Pure synthetic D check. Source pin and candidate pin obtained independently; uses no private files."""
import sys,itertools,csv,os,json
from pathlib import Path
from tempfile import TemporaryDirectory
from collections import Counter
# Run from a clean checkout: python D_oracle.py PATH_TO_TOOLS original|pretyped|final .
# Capture each revision by copying this script separately. No workbook/readback files are inputs.
sys.path.insert(0,str(Path(sys.argv[1]).resolve()))
mode=sys.argv[2]
assert mode in ('original','pretyped','final')
from batch_source_deductions import reviewed_family_details as fam,confirmed_life_deductions as confirmed,MortgageDeductionError as Err
from bulk_salary_only import _life_deductions as triple, evaluate_page, pack_editor_source
from automatic_slip_reference import make_automatic_reference
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from recipient_name import encode
# Exact integer band integration, distinct from production branch formulas and ratios.
def band(p,widths):
 a,b,c=widths
 t=(min(p,a)*4 + min(max(0,p-a),b-a)*2 + min(max(0,p-b),c-b))
 return (t+3)//4
N=(20000,40000,80000);E=(30000,60000,120000);O=(25000,50000,100000);RN=(12000,32000,56000);RO=(15000,40000,70000)
def deds(n,o,c,np,op,elig):
 def general(a,b,r,ex):
  new=band(a,RN if r else E if ex else N);old=band(b,RO if r else O)
  cap=28000 if r else 60000 if ex else 40000
  return max(old,new,min(old+new,cap))
 return tuple(min(general(n,o,r,elig and not r)+general(c,0,r,False)+general(np,op,r,False),70000 if r else 120000)for r in (False,True))
K=['life_new','life_old','medical_care','annuity_new','annuity_old']
T=Counter()
def norm(x):return {k:v for k,v in x.items() if k not in ['EDIT_UNDER23_LIFE_ELIGIBLE_FLAG','PAGE','RECIPIENT_NAME_HEX']}
def rec(p,o,c,np,op,y=2026,flag=None):
 factors=(p,o,c,np,op);nat,_=deds(*factors,flag==1 and y==2026)
 basic=670000 if y==2026 else 630000; total=basic+1000000+380000+nat; taxable=(5200000-total)//1000*1000
 # taxable remains band 1.95m..3.3m in this fixture, no mortgage.
 assert 1950000<taxable<=3300000,taxable
 orig=((taxable//10-97500)*1021//100000)*100
 fields={'salary_gross':7000000,'salary_reference':5200000,'deductions_reference':total,'basic_reference':basic,
 'social_insurance':1000000,'income_tax_withheld':orig,'life_deduction_reference':nat,'dependent_general_count':1, **dict(zip(K,factors))}
 if flag is not None:fields['under23_life_eligible_flag']=int(flag)
 return {'format':'PDF_TEXT','year':y,'warnings':[],'municipality_hint':{'class':'STANDARD'},'fields':fields}
cands=[0,1,12000,12001,19999,20000,20001,20002,29999,30000,30001,39999,40000,40001,41999,42000,42001,59999,60000,60001,79999,80000,80001,99999,100000,100001,119999,120000,120001,10**9]
olds=[0,1,25000,25001,42001,60000,60001,100000,100001,10**9]
bg=[(0,0,0),(1,1,0),(80000,80000,0),(80001,40001,50001),(30001,20001,60001),(0,0,100000)]
is_old=mode=='original'
for p,o,(c,np,op) in itertools.product(cands,olds,bg):
 v=(p,o,c,np,op);r=rec(*v)['fields'];ordinary,enh=[deds(*v,ex) for ex in (False,True)]
 for e,ref in [(False,ordinary),(True,enh)]:
  assert triple(r,year=2026,eligible_under23=e)==ref,(v,e,ref)
  T['oracle tuples']+=1
 for y,z in [(2025,2025),(2025,2026),(2026,2026)]:
  should_hold=(2026 in (y,z) and ordinary!=enh)
  old_false_hold=is_old and 2026 in (y,z) and p>0 and not should_hold
  try:
   a=fam(r,y,z)
   assert not a['has_eligible_under23'] and a['family_count']==1
   out=confirmed(r,z,a)
  except Err as err:
   assert should_hold or old_false_hold,(v,y,z,err)
   T['material HOLD' if should_hold else 'spurious HOLD']+=1
  else:
   assert not should_hold and out==ordinary,(v,y,z,out,ordinary)
   T['allowed']+=1
rows=[]
for y,z in [(2025,2025),(2025,2026),(2026,2026)]:
 for v in [(1,0,0,0,0),(10000,0,0,0,0),(20001,0,0,0,0),(20002,0,0,0,0),(1,100001,0,0,0),(80000,0,80000,80000,0),(10000,100000,0,0,0),(80000,0,80000,79996,0)]:
  ref0,ref1=[deds(*v,e) for e in (False,True)]
  should_hold=(2026 in (y,z) and ref0!=ref1) or (is_old and 2026 in(y,z))
  outcomes=[]
  for flag in (None,0,1):
   e=rec(*v,y=y,flag=flag);a=make_automatic_reference(e,z);outcomes.append(a)
   assert a['status']== ('HOLD' if flag is None and should_hold else 'AUTO_REFERENCE'),(y,z,v,flag,a,ref0,ref1)
   assert (a.get('limit') is not None)==(a['status']=='AUTO_REFERENCE')
   if a['status']!='HOLD':
    ref_r=deds(*v,False)[1];assert a['report_trace']['R_RESIDENT_DEDUCTIONS']==1000000+430000+330000+ref_r
    if y!=z: assert 'ADULT_DEPENDENT_ELIGIBILITY_ASSUMED_NEXT_YEAR' in a['reason']
    if flag is None: assert 'UNDER23_DEPENDENTS_ASSUMED_ELIGIBLE_NEXT_YEAR' not in a['reason']
   assert evaluate_page(1,e)['REASON']=='COMPLEX_DEDUCTIONS_SINGLE_ONLY'
   T['automatic/compact synthetic input pairs']+=1
  if not should_hold:
   assert outcomes[0]['limit']==outcomes[1]['limit']==outcomes[2]['limit']
  # Two-person file: first unknown age, second independently verified flag 0. Neither contaminates the other.
  if y==2025 and z==2025: continue
  for n,flag in enumerate((None,0),1):
   row={'PAGE':n,'RECIPIENT_NAME_HEX':encode('架空 一郎' if n==1 else '架空 二郎'), **pack_editor_source(rec(*v,y=y,flag=flag),z)}
   rows.append(row)
  with TemporaryDirectory()as t:
   ip,op=Path(t)/'in.tsv',Path(t)/'out.tsv'
   with ip.open('w',newline='',encoding='ascii')as s:
    w=csv.DictWriter(s,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
   recalculate_file(ip,op)
   with op.open(encoding='ascii')as s: res=list(csv.DictReader(s,delimiter='\t'))
   assert res[1]['STATUS']=='PROVISIONAL',res[1]
   assert res[0]['STATUS']==('HOLD' if should_hold else 'PROVISIONAL'),(v,y,z,res[0])
   if should_hold: assert res[0]['REFERENCE_LIMIT']==res[0]['FILING_LIMIT']==''
   else: assert norm(res[0])==norm(res[1]),(v,y,z,norm(res[0]),norm(res[1]))
   rows=[];T['edit bridge synthetic persons']+=2
for c in [True,'1',1.0,-1,31,None,{},[]]:
 for key in ('dependent_general_count','under16_count','dependent_special_count','dependent_elderly_count','dependent_cohabiting_elderly_count'):
  f={'life_new':10000,'dependent_general_count':1,key:c}
  try:fam(f,2026,2026)
  except Err:T['invalid counts HELD']+=1
  else:raise AssertionError(f)
for k in K:
 for bad in [True,1.0,-1,'1',{},None,10**9+1]:
  f={**rec(10000,0,0,0,0),'fields':{**rec(10000,0,0,0,0)['fields'],k:bad}}
  a=make_automatic_reference(f,2026);assert a['status']=='HOLD' and not 'limit' in a,(k,bad,a)
  T['invalid premium HELD']+=1
for chang in [{'under23_life_eligible_flag':0,'under16_count':1},{'under23_life_eligible_flag':1,'dependent_general_count':0},{'under23_life_eligible_flag':True},{'under16_count':30},{'under23_life_eligible_flag':2}]:
 f=rec(10000,0,0,0,0)['fields']|chang
 try:fam(f,2026,2026)
 except Err:T['other family gates HELD']+=1
 else:raise AssertionError(f)
for y,z in ((2025,2026),(2026,2026)):
 for key,inc in [('basic_reference',1),('life_deduction_reference',1),('deductions_reference',1),('income_tax_withheld',100),('income_adjustment',1)]:
  ex=rec(10000,0,0,0,0,y);ex['fields'][key]=ex['fields'].get(key,0)+inc
  a=make_automatic_reference(ex,z);assert a['status']=='HOLD' and 'limit' not in a,(y,key,a)
  T['source discrepancies HELD']+=1
for y in (2025,2026):
 for p,val in ((1,True),(1,1.0),(10000,10000.0),(20001,20001.0)):
  e=rec(p,0,0,0,0,y=y);e['fields']['life_deduction_reference']=val
  for fmt in ('PDF_TEXT','STRUCTURED_JSON'):
   e['format']=fmt
   a=make_automatic_reference(e,2026)
   assert a['status']==('AUTO_REFERENCE' if mode=='pretyped' else 'HOLD'),(y,fmt,p,val,a)
   assert ('limit' in a) == (mode=='pretyped')
   T['typed G27 incorrectly admitted' if mode=='pretyped' else 'typed G27 safeguard']+=1
for y,z in ((2025,2025),(2025,2026),(2026,2026)):
 e=rec(0,0,0,0,0,y=y);e['fields'].pop('life_deduction_reference')
 assert make_automatic_reference(e,z)['status']=='AUTO_REFERENCE'
 T['absent G27 legitimate zero']+=1
print(json.dumps(dict(T),sort_keys=True))
