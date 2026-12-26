from pathlib import Path
import sys,json,tempfile,csv,itertools
D=Path(__file__).resolve().parent; P=D.parent
which=sys.argv[1]; sys.path.insert(0,str(P/'root'/which/'tools'))
from batch_manual_edit import recalculate_file,INPUT_COLUMNS
from test_batch_manual_edit import source,data_row
from bulk_salary_only import source_deduction_guard_tags,REPORT_COLUMNS
sf='INVALID_MULTIFORM_SOCIAL_INSURANCE';de='UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW';mis='EDIT_REQUIRED_FIELDS_MISSING'; sg="PDF_G26_INCLUDED_REVIEW";pair="PDF_SOCIAL_AND_DEDUCTIONS_REVIEW";mult="PDF_MULTIPLE_SOURCE_REVIEW"
cases=[]
for fmt in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON'):
 for missing in (('social_insurance',),('social_insurance','income_tax_withheld'),('income_tax_withheld',)):
  for code,want in [([sf],sg),([sf,de],pair),([sf,'INVALID_D_UNKNOWN'],mult),([sf+'S'],mis),([sf,'INVALID_LABELLED_BASIC_REFERENCE'],mult),([sf,'INVALID_EDITOR_LEGACY_SOURCE_REIMPORT'],'EDIT_SOURCE_REIMPORT_REQUIRED')]:
   expected=(want if want.startswith('EDIT_SOURCE_REIMPORT') or (fmt!='STRUCTURED_JSON' and missing==('social_insurance',)) else mis)
   cases.append((fmt,missing,code,expected,'regular'))
for tagtype in ('partial','wrong_year','printed_invalid','unresolved_doc','legacy'):
 v=source();v['fields'].update(deductions_reference=2134567,life_deduction_reference=5000);tags=source_deduction_guard_tags(v,'MORTGAGE_LIFE_PREMIUM_REVIEW')
 if tagtype=='partial':tags=tags[:-1]
 elif tagtype=='wrong_year':tags[2]='EDITOR_ORIG_YEAR_2025'
 elif tagtype=='printed_invalid':tags[3]='EDITOR_ORIG_G06_INVALID'
 elif tagtype=='legacy':tags=['INVALID_EDITOR_LEGACY_SOURCE_REIMPORT']
 cases.append(('PDF_TEXT',('social_insurance',),[sf,*tags],mis if tagtype!='legacy' else 'EDIT_SOURCE_REIMPORT_REQUIRED',tagtype))
rows=[]
for i,(fmt,missing,codes,expected,kind) in enumerate(cases,1):
 r=data_row(i,dict(source(),format=fmt)); r['EDIT_WARNINGS']='|'.join(codes)
 for k in missing:r['EDIT_'+k.upper()]=''
 rows.append(r)
with tempfile.TemporaryDirectory(dir=D) as td:
 t=Path(td);ip=t/'i';out=t/'o'
 with ip.open('w',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
 recalculate_file(ip,out)
 with out.open('r',encoding='ascii',newline='') as f:r=list(csv.DictReader(f,delimiter='\t'))
 bad=[]
 for i,(res,(fmt,missing,cc,expected,kind)) in enumerate(zip(r,cases)):
  assert res['STATUS']=='HOLD' and all(not res[k] for k in ('REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS))
  if res['REASON']!=expected:bad.append((kind,fmt,missing,expected,res['REASON']))
 print(which,len(r),'source-reason mismatches=',len(bad),bad[-4:]);(D/f'D_diagnostic_{which}.json').write_text(json.dumps(dict(rows=r,mismatches=bad)))
