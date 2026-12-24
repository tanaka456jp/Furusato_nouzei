"""Independent synthetic R8/R9 local source-adapter numeric review.
Uses actual reviewed_reference/finish/check from pinned product, independent
NTA salary/quick-tax formula and Kyoto City conditional per-part cap oracle.
No customer originals, Excel/Web, Windows, actual filing or one-stop output.
"""
import copy,hashlib,itertools,json,os,subprocess,sys,collections
from pathlib import Path
from fractions import Fraction
root=Path(sys.argv[1]).resolve();out=Path(sys.argv[2]);sys.dont_write_bytecode=True
sys.path.insert(0,str(root/'tools'))
def blob(path):
 b=path.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
product=blob(root/'tools/review_personal_salary_source.py');fixture=blob(root/'tools/test_review_personal_salary_source.py')
assert product=='63749bda5ab0326628da5aea21053764cf5ec0e0'
assert fixture=='c4ac35ba77a50d7b4d17ee1999ba2bdfb7f48e1b'
from review_personal_salary_source import reviewed_reference,pin_source
from withholding_reader import finish
from research_r8_personal_salary_check import CHECKS
sources={
 'NTA_R8_salary_and_quick_tax':'https://www.nta.go.jp/publication/pamph/koho/kurashi/html/02_1.htm',
 'NTA_salary':'https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1410.htm',
 'NTA_R8_basic':'https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1199.htm',
 'NTA_year_end':'https://www.nta.go.jp/taxes/shiraberu/taxanswer/gensen/2662.htm',
 'Kyoto_R9_reform':'https://www.city.kyoto.lg.jp/gyozai/page/0000354723.html',
 'Kyoto_adjustment':'https://www.city.kyoto.lg.jp/gyozai/page/0000028147.html',
 'Kyoto_non_taxable':'https://www.city.kyoto.lg.jp/gyozai/page/0000028121.html',
 'Kyoto_donation_ratio':'https://www.city.kyoto.lg.jp/gyozai/page/0000054663.html',
 'Kyoto_per_part_cap':'https://www.city.kyoto.lg.jp/gyozai/cmsfiles/contents/0000125/125883/03_R7shiminzei%28P8_28%29.pdf#page=14'}
# Independent NTA table using quarters rather than product band-start formula.
def salary(g):
 if g<=740999:return 0
 if g<=2190999:return g-740000
 if g<=2192999:return 1451000
 if g<=2195999:return 1453000
 if g<=2199999:return 1456000
 quarter=int(Fraction(g,4)//1000)*1000
 if g<3600000:return int(Fraction(quarter)*Fraction(28,10))-80000
 if g<6600000:return int(Fraction(quarter)*Fraction(32,10))-440000
 if g<8500000:return int(Fraction(g)*Fraction(9,10))-1100000
 return g-1950000
def basic(i):return 1040000 if i<=4890000 else 670000 if i<=6550000 else 620000
def quick(t):
 for ceiling,rate,deduct in [(1950000,5,0),(3300000,10,97500),(6950000,20,427500),(9000000,23,636000),(18000000,33,1536000),(40000000,40,2796000),(10**15,45,4796000)]:
  if t<=ceiling:return t*rate//100-deduct
def cat_for(category,i):
 return category if i<=5000000 else 'none'
def make(g,social,category,role,dep,janmarried=False,minor=False,assistance=False,key='a'*32):
 i=salary(g);active=cat_for(category,i);personal={'none':(0,0,0),'widow':(270000,260000,10000),'single_parent':(350000,300000,50000 if role=='mother' else 10000)}[active]
 nd=basic(i)+social+personal[0]
 nt=max(0,i-nd)//1000*1000
 withheld=int(Fraction(quick(nt)*1021,1000)//100)*100
 row={'salary_gross':g,'salary_reference':i,'deductions_reference':nd,'income_tax_withheld':withheld,'social_insurance':social,'basic_reference':basic(i),'under16_count':dep,'income_adjustment':0}
 source={'schema':'furusato-personal-source-review/v1','subject_key':key,'raw':{'schema':'furusato-withholding/v1','year':2026,'fields':row}}
 child={'is_child':True,'same_livelihood':True,'aggregate_after_loss':0,'claimed_elsewhere':False}
 n={'assessment_date':'2026-12-31','ordinary_resident':True,'facts_reviewed':True,'aggregate_income':i,
    'marital_status':'widowed_husband' if category=='widow' else 'unmarried_other','female':category=='widow' or role=='mother','deemed_marriage':False,'has_confirmed_dependent':dep>0,
    'children_complete':True,'children':[copy.deepcopy(child) for _ in range(dep)] if category=='single_parent' else [],'subject_key':key,'reviewed_parent_role':role if category=='single_parent' else None}
 e=copy.deepcopy(n);e['assessment_date']='2027-01-01'
 if janmarried:e['marital_status']='married'
 lf={'resident_year':2027,'municipality':'KyotoCity','municipality_reviewed':True,'subject_key':key,'count_reviewed':True,'same_livelihood_spouse_count':0,'dependent_count':dep,'prior_total_income_after_loss':i,'jan1_life_assistance':assistance,'jan1_minor':minor,'jan1_disabled':False}
 # Independent canonical encoding, separate from pin_source().
 digest=hashlib.sha256(json.dumps(source,sort_keys=True,separators=(',',':'),ensure_ascii=True).encode('ascii')).hexdigest()
 review={'schema':'furusato-personal-facts-review/v1','source_sha256':digest,'reviewed_checks':dict.fromkeys(CHECKS,True),'national':n,'resident':copy.deepcopy(n),'exemption':e,'levy_facts':lf}
 rd=430000+social+personal[1];rt=max(0,i-rd)//1000*1000
 # Kyoto exemption routes, inclusive threshold.
 ordinary_ceiling=450000 if dep==0 else 350000*(dep+1)+420000
 january_special=(active!='none' and not janmarried)
 exempt=assistance or ((minor or january_special) and i<=1350000) or i<=ordinary_ceiling
 diff=50000+personal[2]
 if rt<=2000000:adjust_base=min(diff,rt)
 else:adjust_base=max(50000,diff-(rt-2000000))
 # Independently allocate tax and adjustment first (rather than total*share).
 cityadj=Fraction(adjust_base,25);prefadj=Fraction(adjust_base,100)
 city=int(max(Fraction(rt*8,100)-cityadj,0)//100)*100
 pref=int(max(Fraction(rt*2,100)-prefadj,0)//100)*100
 if exempt:city=pref=0
 ratio_base=rt-diff-max(0,basic(i)-480000)
 if ratio_base<0:ratio=Fraction(9,10)
 else:
  itrate=next(r for up,r in [(1950000,5),(3300000,10),(6950000,20),(9000000,23),(18000000,33),(40000000,40),(10**15,45)] if ratio_base<=up)
  ratio=Fraction(9,10)-Fraction(itrate*1021,100000)
 # Brute monotone binary search in thousand-yen units, independent of product's
 # algebraic boundary formula (condition only, not actual municipal rounding).
 def fits(k):
  d=1000*k
  return d*10<=i*3 and max(0,d-2000)*ratio*4<=city and max(0,d-2000)*ratio<=pref
 low,high=0,i*3//10000
 while low<high:
  mid=(low+high+1)//2
  if fits(mid):low=mid
  else:high=mid-1
 boundary=low*1000 if city and pref else 0
 status='REFERENCE_NO_INCOME_LEVY' if city+pref==0 else 'REFERENCE_SPECIAL_CAP_ONLY' if boundary>2000 else 'REFERENCE_NO_FULL_SPECIAL_CAP'
 expected={'status':status,'year_end_tax':withheld,'salary_income':i,'national_deductions':nd,'resident_deductions':rd,'resident_taxable':rt,'resident_income_levy_parts':[city,pref],'resident_income_levy':city+pref,'statutory_income_levy_non_taxable':exempt,'ratio_basis':ratio_base,'special_ratio_ppm':int(ratio*1000000),'city_special_cap':city//5,'pref_special_cap':pref//5,'special_credit_boundary_reference':boundary}
 return source,review,expected
counter=collections.Counter();status=collections.Counter();differences=[];cap_splits=collections.Counter();split_examples=[]
def observe(source,review,expected=None,group='numeric'):
 before=copy.deepcopy((source,review));got=reviewed_reference(source,review);assert before==(source,review)
 assert got['authority']=='NONE' and all(got[k]=='NOT_EVALUATED' for k in ('donation_limit','filing_limit','one_stop_limit'))
 counter[group]+=1;status[got['status']]+=1
 if expected is None:
  if got['status']!='HOLD' or 'special_credit_boundary_reference' in got:differences.append((group,got))
 else:
  mismatch={k:(v,got.get(k)) for k,v in expected.items() if v!=got.get(k)}
  if mismatch:differences.append((group,source['raw']['fields'],mismatch,got.get('reason')))
  if got.get('status','').startswith('REFERENCE_'):
   city,pref=got['resident_income_levy_parts']; ratio=Fraction(got['special_ratio_ppm'],1000000)
   if city and pref:
    aggregate_upper=min(Fraction(2000)+Fraction(city+pref,5)/ratio,Fraction(got['salary_income']*3,10))
    agg=int(aggregate_upper//1000)*1000
    actual=got['special_credit_boundary_reference']
    cap_splits['positive_both']+=1
    cap_splits['aggregate_same_thousands' if agg==actual else 'aggregate_higher_thousands']+=1
    if agg>actual and len(split_examples)<4:split_examples.append({'city':city,'pref':pref,'ratio_ppm':got['special_ratio_ppm'],'separate':actual,'aggregate_only':agg})
    assert actual<=agg

 return got
grosses={0,740999,741000,741001,1190000,1190001,2090000,2090001,2180000,2190999,2191000,2192999,2193000,2195999,2196000,2199999,2200000,2203999,2204000,3599999,3600000,3603999,3604000,6599999,6600000,6600001,8499999,8500000}
grosses.update(range(800000,8500001,173000))
for gross in sorted(grosses):
 for category,role,dep in [('none','mother',0),('widow','mother',0),('single_parent','mother',1),('single_parent','father',1),('single_parent','mother',2),('single_parent','father',3)]:
  for social in sorted({0,min(gross,180000),min(gross,1),gross//4,gross}):
   for remarried in [False,True]:
    src,review,expected=make(gross,social,category,role,dep,janmarried=remarried)
    observe(src,review,expected)
 # Target exact rate-basis boundaries by setting social premium so resident taxable floor is at edge.
 i=salary(gross);diff=50000;offset=diff+max(0,basic(i)-480000)
 for threshold in [0,1950000,3300000,6950000]:
  for dx in [-1000,0,1000]:
   social=i-430000-offset-threshold-dx
   if 0<=social<=gross:
    src,review,expected=make(gross,social,'none','mother',0)
    observe(src,review,expected,'rate_boundary')
# Source/review tampering measures actual gate behavior.
src0,rev0,exp0=make(2180000,180000,'single_parent','mother',1)
baseline=observe(src0,rev0,exp0,'baseline')
for k,value in src0['raw']['fields'].items():
 for bad in [True,False,1.0,'1',None,-1,10**12+1]:
  src=copy.deepcopy(src0);src['raw']['fields'][k]=bad
  observe(src,rev0,None,'typed_raw_rejections')
 src=copy.deepcopy(src0);del src['raw']['fields'][k];observe(src,rev0,None,'typed_raw_rejections')
 src=copy.deepcopy(src0);src['raw']['fields'][k]=value+1;observe(src,rev0,None,'old_pin_rejections')
for bad in ['personal_name','mortgage_credit','social_insurance_inner','other_tax_credit','foo']:
 src=copy.deepcopy(src0);src['raw']['fields'][bad]=0;observe(src,rev0,None,'typed_raw_rejections')
for field in ['national','resident','exemption','levy_facts']:
 rev=copy.deepcopy(rev0);rev[field]['subject_key']='b'*32;observe(src0,rev,None,'subject_rejections')
for field in ['national','resident','exemption']:
 rev=copy.deepcopy(rev0);rev[field]['aggregate_income']+=1;observe(src0,rev,None,'income_rejections')
for k in ['salary_reference','deductions_reference','income_tax_withheld','basic_reference','income_adjustment']:
 src=copy.deepcopy(src0);src['raw']['fields'][k]+=1;rev=copy.deepcopy(rev0);rev['source_sha256']=pin_source(src);observe(src,rev,None,'repinned_mismatch_rejections')
for key in CHECKS:
 for value in [None,False,1,'true']:
  rev=copy.deepcopy(rev0);rev['reviewed_checks'][key]=value;observe(src0,rev,None,'attestation_rejections')
for k,val in [('resident_year',2026),('municipality','Uji'),('dependent_count',0),('prior_total_income_after_loss',0),('same_livelihood_spouse_count',1),('jan1_disabled',True)]:
 rev=copy.deepcopy(rev0);rev['levy_facts'][k]=val;observe(src0,rev,None,'jurisdiction_scope_rejections')
# Real CLI duplicate keys, bad stdout privacy.
env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1')
for json_payload,expected_code in [(json.dumps({'source':src0,'review':rev0}).encode(),0),(b'{"source":{},"review":{},"review":{}}',2),(b'{"source":{"schema":1,"schema":2},"review":{}}',2),(b'{"source":{},"review":{"resident":{"subject_key":"x","subject_key":"y"}}}',2),(b'[]',2)]:
 p=subprocess.run([sys.executable,str(root/'tools/review_personal_salary_source.py')],input=json_payload,capture_output=True,env=env)
 assert p.returncode==expected_code and b'a'*32 not in p.stdout and rev0['source_sha256'].encode() not in p.stdout
 assert json.loads(p.stdout)['authority']=='NONE'
 counter['CLI']+=1
# Deterministic source/reference mutation after capture: instrument the call
# boundary only and mutate the caller-owned originals, not detached inputs.
import review_personal_salary_source as adapter
f_orig=adapter.check
for mutation in ('source_amount','source_subject','review_role','review_income','review_scope'):
 src,rev,exp=make(2180000,180000,'single_parent','mother',1)
 expected=adapter.reviewed_reference(src,rev)
 def wrapper(**kw):
  if mutation=='source_amount':src['raw']['fields']['basic_reference']+=1
  elif mutation=='source_subject':src['subject_key']='b'*32
  elif mutation=='review_role':rev['resident']['reviewed_parent_role']='father'
  elif mutation=='review_income':rev['national']['aggregate_income']+=1
  elif mutation=='review_scope':rev['levy_facts']['municipality']='Uji'
  return f_orig(**kw)
 adapter.check=wrapper
 try:actual=adapter.reviewed_reference(src,rev);assert actual==expected,mutation
 finally:adapter.check=f_orig
 counter['detached_snapshot_mutation']+=1
# Exact primitive shape; bounded recursive/cyclic/non-JSON direct inputs.
src,rev,_=make(2180000,180000,'single_parent','mother',1)
badsrc=copy.deepcopy(src);badsrc['raw']['fields']['basic_reference']=object()
assert adapter.reviewed_reference(badsrc,rev)['status']=='HOLD';counter['invalid_primitive_snapshot']+=1
cycle={};cycle['x']=cycle
assert adapter.reviewed_reference(src,cycle)['status']=='HOLD';counter['invalid_primitive_snapshot']+=1
huge=copy.deepcopy(rev);huge['unknown']=[0]*10001
assert adapter.reviewed_reference(src,huge)['status']=='HOLD';counter['invalid_primitive_snapshot']+=1
class FalseSchema:
 def __eq__(self,x):return True
custom=copy.deepcopy(src);custom['schema']=FalseSchema()
assert adapter.reviewed_reference(custom,rev)['status']=='HOLD';counter['invalid_primitive_snapshot']+=1
record={'product_blob':product,'fixture_blob':fixture,'groups':counter,'status':status,'per_part_caps':cap_splits,'per_part_examples':split_examples,'dependency_blobs':{p.name:blob(p) for p in (root/'tools').glob('*.py') if not p.name.startswith('test_')},'mismatches':differences,'baseline':baseline,'sources':sources,'scope':'Actual Linux Python, synthetic data; no real documents, Excel, Web, Windows or final donation burden. Independent reference uses explicit same-data and caps assumptions. Caller-managed subject/pin not authentication; mutation after primitive capture tested, untrusted concurrent writers during snapshot are not authenticated.','CSharp':'NOT_RUN','Windows':'NOT_RUN','Excel':'NOT_RUN','real_documents':'NOT_RUN','final_donation':'NOT_EVALUATED'}
out.write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'groups':counter,'status':status,'mismatch_count':len(differences),'examples':differences[:8],'per_part_caps':cap_splits,'per_part_examples':split_examples},ensure_ascii=False))
