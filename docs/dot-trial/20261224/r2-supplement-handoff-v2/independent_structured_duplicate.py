import csv, json, pathlib, tempfile, sys, math, importlib.metadata
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent/'tools'))
from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
from audit_withholding_reconciliation import progressive_income_tax
from bulk_salary_only import native_hold_reason
# Constant independently constructed statutory salary at gross 9.10m, 60k G47.
gross=9_100_000; g47=60_000; salary=7_090_000; basic=620_000
def slip(family):
 d={'salary_gross':gross,'salary_reference':salary,'income_adjustment':g47,'social_insurance':1_000_000,'basic_reference':basic, family:1}
 d['deductions_reference']=1_000_000+basic+(630_000 if family=='dependent_special_count' else 0)
 taxable=max(0,salary-d['deductions_reference'])//1000*1000
 # At 3.30m–6.95m taxable bracket, independent marginal formula.
 assert 3_300_000<=taxable<=6_949_000
 d['income_tax_withheld']=((taxable*20//100-427_500)*1021//100000)*100
 return d
results={'positive':0,'duplicate_rejected':0,'conflict_held':0,'mark_reason_preserved':0}
with tempfile.TemporaryDirectory(prefix='synthetic-g47-d-') as td:
 p=pathlib.Path(td)
 for family in ('dependent_special_count','under16_count'):
  d=slip(family)
  for ext in ('json','csv','tsv'):
   f=p/('source.'+ext)
   def write_pairs(pairs):
    if ext=='json':
     fields=','.join(json.dumps(k)+':'+json.dumps(v) for k,v in pairs)
     f.write_text('{"schema":"furusato-withholding/v1","year":2026,"fields":{'+fields+'}}',encoding='utf-8')
    else:
     with f.open('w',encoding='utf-8',newline='') as h:
      w=csv.writer(h,delimiter=',' if ext=='csv' else '\t');w.writerow(['field','value']);w.writerow(['year',2026]);w.writerows(pairs)
   write_pairs(d.items())
   a=make_automatic_reference(extract(f),2026)
   assert a['status']=='AUTO_REFERENCE' and 'UNDER23_SALARY_ADJUSTMENT_ASSUMED' in a['reason'],(family,ext,a)
   results['positive']+=1
   for key in (family,'income_adjustment','salary_reference','deductions_reference','income_tax_withheld','under23_life_eligible_flag','dependent_general_count'):
    for x,y in ((0,1),(1,1),(None,1),(31,1)):
     pairs=[(k,v) for k,v in d.items() if k!=key]+[(key,x),(key,y)]
     write_pairs(pairs)
     try: result=extract(f)
     except ValueError: results['duplicate_rejected']+=1
     else: raise AssertionError((family,ext,key,x,y,result))
   for k,v in [('under23_life_eligible_flag',0),('dependent_elderly_count',31),('dependent_general_count',1),('dependent_cohabiting_elderly_count',1)]:
    write_pairs({**d,k:v}.items())
    a=make_automatic_reference(extract(f),2026)
    assert a['status']=='HOLD' and 'limit' not in a,(family,ext,k,v,a)
    results['conflict_held']+=1
for flag in ('UNSUPPORTED_WIDOW_MARK_REVIEW','UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW'):
 for format in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','STRUCTURED_TEXT'):
  for warn in ('','UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW','UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW','OTHER_UNKNOWN'):
   warnings=[flag]+([warn] if warn else [])
   code=native_hold_reason({'format':format,'warnings':warnings})
   if format.startswith('STRUCTURED'): assert code=='AUTO_SOURCE_HOLD'
   elif not warn: assert code==('PDF_WIDOW_MARK_REVIEW' if 'WIDOW' in flag else 'PDF_SINGLE_PARENT_MARK_REVIEW')
   elif 'DEDUCTION' in warn: assert code==('PDF_WIDOW_AND_DEDUCTIONS_REVIEW' if 'WIDOW' in flag else 'PDF_SINGLE_PARENT_AND_DEDUCTIONS_REVIEW')
   else: assert code=='PDF_MULTIPLE_SOURCE_REVIEW'
   results['mark_reason_preserved']+=1
print(json.dumps({'classification':'LIMITED_REVIEWED_SYNTHETIC_ACTUAL', 'cases':sum(results.values()),'counts':results, 'windows_excel':'NOT_RUN','actual_slips':'NOT_RUN'},indent=2))
