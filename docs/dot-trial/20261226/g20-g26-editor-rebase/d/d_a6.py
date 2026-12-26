from pathlib import Path
import sys,tempfile,json,itertools
D=Path(__file__).resolve().parent; A=D.parent/'a'; which=sys.argv[1]
sys.path.insert(0,str((A/'edge'/('v5stage' if which=='old' else 'v6stage')/'tools').resolve()))
from test_native_unassigned_count import add_page,new_doc,setup
from bulk_salary_only import all_page_rows,REPORT_COLUMNS
from test_native_personal_relief import NativePersonalReliefMarks as F
setup()
cases=[]
for (x,y),(orphan,count) in itertools.product(((315,308),(350,690)),itertools.product(('01','0'),('0','1'))):
 cases.append((f'remote_{x}_{y}_{count}_orphan_{orphan}',[(x,y,'G20'),(x+60,y,count),(110,225,orphan)],None))
for (x,y),count in itertools.product(((315,308),(350,690)),('0','1')):
 remote=[(x,y,'G20'),(x+60,y,count)]
 cases.append((f'remote_{x}_{y}_{count}_only',remote,7000 if count=='0' else 0))
 cases.append((f'remote_{x}_{y}_{count}_local_owned',remote+[(50,225,'N18'),(110,225,'2')],7000 if count=='0' else 0))
# Nonstandard bounded G20 is its own valid reading regardless of nearby geometry.
for xx in (21,75):
 cases.append((f'local_shifted_{xx}',[(xx,225,'G20'),(110,225,'1')],0))
 cases.append((f'local_shifted_{xx}_orphan',[(xx,225,'G20'),(110,225,'1'),(110,187,'0')],None))
cases.extend([('local_zero_owned',[(50,225,'G20'),(110,225,'0'),(50,187,'E03'),(110,187,'1')],7000),
 ('local_zero_outside',[(50,225,'G20'),(110,225,'0'),(540,700,'1')],7000),
 ('other_right_column',[(50,225,'G20'),(110,225,'0'),(320,187,'1')],7000),
 ('known_caption',[(50,225,'G20'),(110,225,'0'),(85,187,'Page'),(110,187,'1')],7000),
 ('dup_label',[(50,225,'G20'),(110,225,'0'),(315,308,'G20'),(375,308,'1')],None)])
with tempfile.TemporaryDirectory(dir=D) as td,new_doc() as doc:
 for _,tokens,_ in cases:add_page(doc,tokens)
 fn=Path(td)/'invented.pdf';fn.write_bytes(doc.tobytes());rows=all_page_rows(fn,target_year=2026)
 assert len(rows)==len(cases)
 result=[]
 for row,(name,_,expected) in zip(rows,cases):
  actual=(row['STATUS'],row['REFERENCE_LIMIT']);wanted=('HOLD','') if expected is None else ('PROVISIONAL',expected)
  result.append([name,*actual,row['REASON'],wanted])
  if actual[0]=='HOLD':assert all(not row[k] for k in ('REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*REPORT_COLUMNS))
 bad=[r for r in result if tuple(r[1:3])!=tuple(r[4])]
(D/f'D_A6_{which}.json').write_text(json.dumps(result,indent=1));print(which,len(result),'unexpected',bad,flush=True)
