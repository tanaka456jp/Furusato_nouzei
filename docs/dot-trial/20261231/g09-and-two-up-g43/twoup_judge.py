from pathlib import Path
import json,hashlib,sys
D=Path(__file__).resolve().parent; v=sys.argv[1]
load=lambda n:json.loads((D/n).read_text())
sources=dict(dedicated='base',formal='base-formal',min='base-min')
report={}; exactsame={}
failed=[]
for branch,base in sources.items():
 expected_file=D/(v+'-'+branch+'.json')
 if not expected_file.exists():continue
 old=load(base+'.json');new=load(expected_file.name);o,n=old['result'],new['result']
 assert old['pdf']==new['pdf'] and len(o)==len(n)==19
 changed={}; unchanged=[]; formerly_unsafe=0
 for i,(orig,rev) in enumerate(zip(o,n)):
  case,s=orig['case'],orig['slot']; key=f'{case}/{s}'
  reject=case=='left' and s==1 or case=='right' and s==2 or case=='both' or case=='malformed' and s==1 or case=='matched-v-conflict' and s==2 or case=='page-break-cross' and s==1 or case=='last-left'
  if not reject:
   if rev!=orig:failed.append([branch,key,'regression: unaffected fields, status, warnings, person edited'])
   unchanged.append(key);continue
  if orig['limit']==34000:formerly_unsafe+=1
  if not (rev['status']==rev['edit']=='HOLD' and rev['limit']==rev['edit_limit']=='' and any('spouse_income_reference' in w for w in rev['warnings']) and 'spouse_income_reference' not in rev['fields'] and rev['name']==orig['name'] and {k:v for k,v in orig['fields'].items() if k!='spouse_income_reference'}==rev['fields'] and set(orig['warnings'])-{'SPOUSE_AGE_AND_INCOME_REVIEW'}<=set(rev['warnings'])):failed.append([branch,key,'not HOLD with warning and unchanged other fields'])
  changed[key]={'old':orig['status'],'new':rev['status'],'old_limit':orig['limit'],'limit':rev['limit'],'reason':rev['warnings']}
 report[branch]={'old_exposed':formerly_unsafe,'expected_hold':len(changed),'untouched':len(unchanged),'changed':changed,'unaffected':unchanged}
r=dict(fixture_sha256=hashlib.sha256((D/'synthetic.pdf').read_bytes()).hexdigest(),runtime='Linux/PDFium synthetic only',test_count='19 people/10 physical pages, initial batch plus unedited exported TSV replay; no Windows/Excel',report=report,failures=failed)
(D/(v+'-judgment.json')).write_text(json.dumps(r,ensure_ascii=False,indent=1));print([(b,data['expected_hold'],data['old_exposed'],data['untouched']) for b,data in report.items()],failed)
