"""Independent synthetic payroll-adjustment check; no customer files, network or Excel."""
import argparse, collections, copy, csv, hashlib, json, sys, tempfile, importlib.util
from decimal import Decimal as D, ROUND_CEILING
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('product',type=Path);p.add_argument('output',type=Path);p.add_argument('--reader',type=Path);a=p.parse_args()
t=a.product.resolve()/'tools';sys.path.insert(0,str(t))
if a.reader:
 spec=importlib.util.spec_from_file_location('withholding_reader',a.reader);mod=importlib.util.module_from_spec(spec);sys.modules['withholding_reader']=mod;spec.loader.exec_module(mod)
import withholding_reader as reader
from automatic_slip_reference import make_automatic_reference as calculate
from batch_manual_edit import recalculate_file,INPUT_COLUMNS
from bulk_salary_only import pack_editor_source
counts=collections.Counter(); misses=[]
def check(grp,tag,ok):
 counts[grp]+=1
 if not ok: misses.append((grp,tag))
def pin(p):
 b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def fixture(g,y,kind='under16_count',city='STANDARD'):
 adj=int((D(min(g,10_000_000)-8_500_000)/10).to_integral_value(rounding=ROUND_CEILING))
 salary=g-1_950_000-adj
 basic=({2025:630_000,2026:670_000} if salary<=6_550_000 else {2025:580_000,2026:620_000})[y]
 dep=kind=='dependent_special_count'
 soc=1_034_000; nt=soc+basic+(630_000 if dep else 0)
 taxable=(salary-nt)//1000*1000
 levels=[(1_950_000,5,0),(3_300_000,10,97_500),(6_950_000,20,427_500),(9_000_000,23,636_000),(18_000_000,33,1_536_000),(40_000_000,40,2_796_000)]
 rate,off=next((r,o) for hi,r,o in levels if taxable<=hi)
 normal=taxable*rate//100-off; g08=int(D(normal)*D('1.021')/100)*100
 loc=soc+430000+450000*dep;lt=(salary-loc)//1000*1000;diff=50000+180000*dep
 adjlev=D(max(50000,diff-(lt-2000000)))*D('0.05')
 base=D(lt)/10-adjlev;cs=D('.6') if city=='STANDARD' else D('.8')
 levy=sum(int(base*frac/100)*100 for frac in (cs,1-cs))
 ratio=next(r for hi,r in [(1950000,84895),(3300000,79790),(6950000,69580),(9000000,66517),(18000000,56307)] if lt-diff-(basic-480000)<=hi)
 lim=int((2000+D(levy)/5/(D(ratio)/100000))/1000)*1000
 f=dict(salary_gross=g,salary_reference=salary,income_adjustment=adj,basic_reference=basic,
        social_insurance=soc,deductions_reference=nt,income_tax_withheld=g08);f[kind]=1
 return dict(schema='furusato-withholding-extract/v1',status='READY_FOR_EXCEL_CROSSCHECK',year=y,format='STRUCTURED_JSON',warnings=[],municipality_hint={'class':city},fields=f),(salary,nt,loc,lt,levy,ratio*10,lim)
def numeric(r): return r.get('status')=='AUTO_REFERENCE' and isinstance(r.get('limit'),int)
def held(r): return r.get('status')=='HOLD' and not any(r.get(k) is not None for k in ('limit','filing_limit'))
grosses=sorted(set([8500000+i for i in range(1,22)]+[9999989+i for i in range(24)]+[9050000,12500000,19999999,20000000]))
for year in (2025,2026):
 for g in grosses:
  for family in ('under16_count','dependent_special_count'):
   for city in ('STANDARD','DESIGNATED'):
    e,ex=fixture(g,year,family,city);r=calculate(e,year);u=r.get('report_trace',{})
    ok=numeric(r) and (r['salary_income'],e['fields']['deductions_reference'],u['R_RESIDENT_DEDUCTIONS'],u['R_RESIDENT_TAXABLE'],u['R_RESIDENT_LEVY'],u['R_SPECIAL_RATIO_PPM'],r['limit'])==ex and 'UNDER23_SALARY_ADJUSTMENT_ASSUMED' in r['reason']
    check('independent_reference',f'{year}/{g}/{family}/{city}',ok)
def mut(d={},meta={},drop=()):
 e,_=fixture(9_000_000,2026); e['fields'].update(d)
 for k in drop:e['fields'].pop(k,None)
 e.update(meta);return e
sample=mut()['fields']
bad=[mut(d={k:v}) for k,vals in {
 'salary_reference':[sample['salary_reference']+1,sample['salary_reference']-1],
 'deductions_reference':[sample['deductions_reference']+1,sample['deductions_reference']+50_000],
 'income_tax_withheld':[sample['income_tax_withheld']+1,0],
 'income_adjustment':[49999,50001,50000.0,True],
 'under16_count':[0,-1,31,True,1.0],
 'dependent_special_count':[True,30],
 'under23_life_eligible_flag':[0,True,'1'],
 'mortgage_credit':[100],'mortgage_possible_credit':[100],'mortgage_occupancy_year':[2021],
 'spouse_deduction_reference':[380000],'spouse_eligibility_flag':[1],
 'special_relative_count':[1],'special_relative_deduction_reference':[630000],
}.items() for v in vals]+[mut(drop=('under16_count',)),mut(d={'under16_count':0,'under23_life_eligible_flag':1,'dependent_general_count':1}),mut(meta={'format':'PDF_TEXT'}),mut(meta={'format':'TEXT_LABELS'}),mut(meta={'warnings':['MORTGAGE_CREDIT_MISSING']}),mut(meta={'warnings':['INVALID_AMOUNT_REVIEW']}),mut(meta={'warnings':None})]
for i,e in enumerate(bad):check('direct_rejection',i,held(calculate(e,2026)))
for y,target in [(2025,2026),(2026,2025)]:
 for n in grosses:check('cross_year',f'{y}/{target}/{n}',held(calculate(fixture(n,y)[0],target)))
for n in (8500000,8499999,20000001):
 e=mut(d={'salary_gross':n});check('threshold_rejection',n,held(calculate(e,2026)))
with tempfile.TemporaryDirectory() as td:
 base=Path(td)
 for ext in ('json','tsv','csv'):
  def input_receipt(r):
   path=base/f'synth.{ext}'
   if ext=='json':path.write_text(json.dumps({'schema':'furusato-withholding/v1','year':r['year'],'fields':r['fields']}))
   else:
    with path.open('w') as h:
     w=csv.writer(h,delimiter='\t' if ext=='tsv' else ',');w.writerow(['field','value']);w.writerows({'year':r['year'],**r['fields']}.items())
   return reader.extract(path)
  def input_result(r):return calculate(input_receipt(r),r['year'])
  for k,v in [('under23_life_eligible_flag',0),('dependent_special_count',31),('dependent_special_count',True),('dependent_general_count',30),('dependent_elderly_count',31),('dependent_cohabiting_elderly_count',31),('under23_life_eligible_flag',2),('under23_life_eligible_flag',''),('under23_life_eligible_flag','yes'),('spouse_eligibility_flag',1),('special_relative_count',1)]:
   check('actual_structured_contradiction',f'{ext}/{k}={v}',held(input_result(mut(d={k:v}))))
  check('actual_structured_under16',ext,numeric(input_result(mut())))
  # Pre-V2 absence of adult counts is a conservative HOLD; the new reader is required to preserve them.
  e,ex=fixture(9_000_001,2026,'dependent_special_count');r=input_result(e)
  check('actual_structured_adult',ext,numeric(r) and r['salary_income']==ex[0] and r['report_trace']['R_RESIDENT_DEDUCTIONS']==ex[2])
  for role in ('under16_count','dependent_special_count'):
   for flag in (0,1,2,True):
    z,expected=fixture(9_000_001,2025,role);z['fields']['under23_life_eligible_flag']=flag;v=input_result(z); legal=type(flag) is int and flag==1;check('actual_structured_age_flag',f'{ext}/{role}/{flag}',numeric(v) if legal else held(v))
  for key in ('under23_life_eligible_flag','dependent_general_count','dependent_special_count','dependent_elderly_count','dependent_cohabiting_elderly_count'):
   z,_=fixture(9_000_000,2026);z['fields'].update(income_adjustment=0);z['fields'][key]=31;check('unchanged_zero_reader_scope',f'{ext}/{key}',key not in input_receipt(z)['fields'])
 rows=[];expects=[]
 for n in [8500001,9999999,10000001]:
  for role in ('under16_count','dependent_special_count'):
   e,ex=fixture(n,2026,role);e['format']='PDF_TEXT'
   for mode in ['ok','flag','cross','warning','mismatch']:
    a1=copy.deepcopy(e);target=2025 if mode=='cross' else 2026
    if mode=='flag':a1['fields']['under23_life_eligible_flag']=0
    if mode=='warning':a1['warnings']=['AMBIGUOUS_INPUT']
    if mode=='mismatch':a1['fields']['income_adjustment']+=1
    rows.append(dict(PAGE=len(rows)+1,RECIPIENT_NAME_HEX='',**pack_editor_source(a1,target)))
    expects.append((mode=='ok',a1['fields']['income_tax_withheld'],ex))
 i,o=base/'edit.tsv',base/'out.tsv'
 with i.open('w',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
 n=recalculate_file(i,o)
 with o.open(encoding='ascii',newline='') as f:r=list(csv.DictReader(f,delimiter='\t'))
 check('editor_count','all',len(rows)==n==len(r))
 for j,(x,(ok,src,ex)) in enumerate(zip(r,expects)):
  detail=(x['STATUS']=='PROVISIONAL' and int(x['REFERENCE_LIMIT'])==ex[-1] and int(x['SOURCE_TAX'])==src and int(x['TOTAL_DEDUCTIONS'])==ex[1]) if ok else (x['STATUS']=='HOLD' and x['REFERENCE_LIMIT']==x['FILING_LIMIT']=='')
  check('real_editor',j+1,detail)
bas=a.product/'vba'/'TaxLawUpdater.bas'
check('label_only','VBA',all(k in bas.read_text(encoding='utf-8-sig') for k in ('SALARY_ADJUSTMENT_FAMILY_REVIEW','EDIT_INCOME_ADJUSTMENT_REVIEW')))
sources=['https://www.nta.go.jp/taxes/shiraberu/taxanswer/shotoku/1411.htm','https://www.city.kyoto.lg.jp/gyozai/page/0000028130.html','https://www.city.habikino.lg.jp/soshiki/soumu/zeimuka/shiminzei/tax_reform/11387.html']
files=[t/f for f in ('batch_source_deductions.py','automatic_slip_reference.py','batch_manual_edit.py','bulk_salary_only.py')]+[a.reader or t/'withholding_reader.py',bas]
res=dict(scope='Synthetic same-year provisional family G47; identical eligibility does not establish an actual taxpayer; editor recomputes scenario G08 and preserves original entered value. Unsupported source families may be held.',observed='HOLD' if misses else 'LIMITED_REVIEWED',groups=counts,cases=sum(counts.values()),failed=misses,pins={f.name:pin(f) for f in files},official=sources,not_run=['real recipients','Windows','Excel VBA execution','filing acceptance','wider allowances and special disability','pension income'])
a.output.write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n');print(json.dumps({k:res[k] for k in ('observed','cases','failed')},ensure_ascii=False))
