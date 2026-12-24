import json, subprocess, sys
from pathlib import Path
probe=r"""
import json
from test_source_salary_high_adjustment import *
out={}
for y in (2025,2026):
 for g in (8_500_001,8_500_009,8_500_010,8_500_011,9_000_000,9_999_998,9_999_999,10_000_000,10_000_001,19_999_999,20_000_000):
  f=(min(10_000_000,g)-8_500_000+9)//10
  for tag,e in [('absent',make(y,g,MISSING)),('zero',make(y,g,0)),('unproved',make(y,g,f)),('missing_family',make(y,g,f)),('explicit_under16',make(y,g,f))]:
   if tag=='explicit_under16':e['fields']['under16_count']=1
   if tag=='missing_family':del e['fields']['under16_count']
   out[f'{y}:{g}:{tag}']=make_automatic_reference(e,y)
  for a in sorted({f+1,f-1,150_001,42}-{0,f}):
   out[f'{y}:{g}:arith:{a}']=make_automatic_reference(make(y,g,a),y)
  for i,(a,raw) in enumerate(((MISSING,g-1_950_000-f),(0,g-1_950_000-f),(f,g-1_950_000))):
   out[f'{y}:{g}:salary:{i}']=make_automatic_reference(make(y,g,a,raw),y)
print(json.dumps(out))
"""
d=Path(__file__).resolve().parent
old,new=(json.loads(subprocess.check_output([sys.executable,'-B','-c',probe],cwd=d/s/'tools',text=True)) for s in ('old','new'))
counts={"unchanged_zero_or_absent":0,"old_unsafe_auto_to_hold":0,"supported_amount_and_trace_preserved":0,"arith_and_g05_invalid_unchanged":0}
for k,a in old.items():
 b=new[k];tag=k.split(':')[2]
 if tag in ('absent','zero'):
  assert a==b,(k,a,b);counts['unchanged_zero_or_absent']+=1
 elif tag in ('unproved','missing_family'):
  assert a['status']=='AUTO_REFERENCE' and b=={'status':'HOLD','reason':'SALARY_ADJUSTMENT_FAMILY_REVIEW'},(k,a,b)
  counts['old_unsafe_auto_to_hold']+=1
 elif tag=='explicit_under16':
  baseline=old[k.rsplit(':',1)[0]+':unproved'];assert baseline['status']==b['status']=='AUTO_REFERENCE'
  assert baseline['limit']==b['limit'] and baseline['salary_income']==b['salary_income'] and baseline['report_trace']==b['report_trace'],(k,baseline,b)
  assert 'UNDER23_SALARY_ADJUSTMENT_ASSUMED' in b['reason']
  counts['supported_amount_and_trace_preserved']+=1
 else:
  assert a==b=={'status':'HOLD','reason':'SALARY_REFERENCE_NOT_RECONCILED'},(k,a,b)
  counts['arith_and_g05_invalid_unchanged']+=1
print(json.dumps({'status':'LIMITED_REVIEWED','cases':sum(counts.values()),'groups':counts,'note':'old numerical hypothesis versus new explicit family model; not real taxpayer validation'},indent=2))
