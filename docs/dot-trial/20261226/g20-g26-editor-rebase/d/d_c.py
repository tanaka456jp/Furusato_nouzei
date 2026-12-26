from pathlib import Path
import sys,json,csv,itertools,tempfile
D=Path(__file__).resolve().parent; P=D.parent
which=sys.argv[1]; sys.path.insert(0,str(P/'c'/which/'tools'))
from batch_manual_edit import recalculate_file,INPUT_COLUMNS
from bulk_salary_only import REPORT_COLUMNS, EDIT_COLUMNS, NATIVE_REVIEW_REASONS
from test_batch_manual_edit import source,data_row
generic='EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW'
cases=[]
for fmt in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON'):
 for code,tag in NATIVE_REVIEW_REASONS.items():
  for warning,exp in [([code],tag),([code,code],tag),([code,'INVALID_D_UNKNOWN'],'PDF_MULTIPLE_SOURCE_REVIEW')]:
   cases.append((fmt,warning,exp if fmt!='STRUCTURED_JSON' else generic))
for (a,alpha),(b,beta) in itertools.combinations(NATIVE_REVIEW_REASONS.items(),2):
 cases.append(('PDF_TEXT',[a,b],alpha if alpha==beta else 'PDF_MULTIPLE_SOURCE_REVIEW'))
for c in ('INVALID_D_UNKNOWN','INVALID_LABELLED_basic_referenceX','UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW0'):
 cases.append(('PDF_TEXT',[c],generic))
res=[]; changed=0
with tempfile.TemporaryDirectory(dir=D) as td:
 t=Path(td); 
 for num,start in enumerate(range(0,len(cases),75)):
  rows=[]
  for n,(fmt,wr,exp) in enumerate(cases[start:start+75],1):rows.append(data_row(n,dict(source(),format=fmt,warnings=wr)))
  rows.append(data_row(len(rows)+1,source()))
  inp=t/f'i{num}';out=t/f'o{num}'
  with inp.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
  assert recalculate_file(inp,out)==len(rows)
  with out.open('r',encoding='ascii',newline='') as f:r=list(csv.DictReader(f,delimiter='\t'))
  assert r[-1]['STATUS']=='PROVISIONAL' and r[-1]['REFERENCE_LIMIT']
  for entry,inp_row,(_,warnings,expected) in zip(r[:-1],rows,cases[start:start+75]):
   assert entry['STATUS']=='HOLD' and all(not entry[k] for k in ('REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS))
   assert entry['REASON']==(expected if which=='stage' else generic),(warnings,expected,entry['REASON'])
   changed+=entry['REASON']!=generic
   res.append(entry)
  res.append(r[-1])
(D/f'D_C_rows_{which}.json').write_text(json.dumps(res))
print(which,len(cases),len(res)-len(cases),'sibling controls',changed,'specific diagnoses')
