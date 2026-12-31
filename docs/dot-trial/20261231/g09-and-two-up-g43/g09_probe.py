import fitz,csv,json,subprocess,sys,hashlib,shutil
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
ROOT=Path(__file__).resolve().parent; SHARED=ROOT.parent
def F(g09,g13,g43,delta,name):return (name,g09,g13,g43,delta)
cases=[F(1,None,None,0,'missing'),F(1,'','',0,'empty'),F(1,0,None,0,'zero13'),F(1,None,0,0,'zero43'),F(1,0,0,0,'zero-both'),F(1,None,None,380000,'missing-residual'),F(1,None,0,380000,'inferred0'),F(1,None,210000,380000,'inferred210k'),F(1,380000,210000,380000,'both-ordinary'),F(1,380000,620000,380000,'both-threshold'),F(1,380000,620001,380000,'above-threshold'),F(0,None,None,0,'normal0'),F(None,None,None,0,'normal-absent'),F(0,0,0,0,'normal-explicit-zeros'),F(2,None,None,0,'invalid2'),F(7,None,None,0,'invalid7'),F(0,380000,0,380000,'contradiction0-both-ordinary'),F(1,None,0,0,'zero43-duplicate'),F('A',None,None,0,'textflag'),F(1,None,300000,379999,'residual-insufficient'),F(None,None,0,380000,'no-flag-but-residual'),F(0,None,0,380000,'false-flag-with-residual'),F(1,380000,None,380000,'missing-income')]
def emit():
 with fitz.open() as doc:
  for name,g09,g13,g43,diff in cases:
   p=doc.new_page(width=610,height=850)
   p.insert_font(fontname='jp',fontbuffer=fitz.Font('cjk').buffer)
   p.insert_text((48,32),'令和８年分 給与所得の源泉徴収票',fontsize=10,fontname='jp')
   # Original synthetic amounts. Taxes are sealed fixture inputs, not an independent tax verdict.
   basic,social,sal=1040000,350000,2440000
   total=basic+social+diff;tax=((sal-total)//1000*1000*5*1021//100000)//100*100
   for i,(code,val) in enumerate([('G04',3600000),('G05',sal),('G06',total),('G08',tax),('G09',g09),('G13',g13),('G26',social),('G43',g43),('G46',basic)]):
    if val is None:continue
    p.insert_text((50,70+i*28),code,fontsize=10);p.insert_text((115,70+i*28),str(val),fontsize=10)
  doc.save(ROOT/'cases.pdf',deflate=True,garbage=3)
def read(x):
 with x.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
def run(spec):
 name,base=spec; T=(ROOT/name/'tools');T.mkdir(parents=True,exist_ok=True)
 for x in (SHARED/'furu-31-1335-g09-root'/base/'tools').glob('*.py'):shutil.copy(x,T/x.name)
 if name.endswith('-old'):shutil.copy(SHARED/'furu-31-1235-formal-c/base/tools/batch_source_deductions.py',T)
 sha=subprocess.check_output(['git','hash-object',str(T/'batch_source_deductions.py')],text=True).strip()
 assert sha in ('a5db60c19e9d41fdc7b7ed5a3b0eb2f94e22550c','feccfeadf24b12c0b23842aba8f93805ba06d2fd'),sha
 def cli(a,b,*extra):
  r=subprocess.run([sys.executable,'-B',str(T/'withholding_reader.py'),'--input',str(a),'--output',str(b),*extra],capture_output=True,timeout=55)
  if r.returncode:raise ValueError((r.returncode,r.stdout,r.stderr))
 a=T.parent/'import.tsv'; e=T.parent/'edit.tsv'; o=T.parent/'output.tsv'
 cli(ROOT/'cases.pdf',a,'--batch-bridge','--batch-target-year','2026');rows=read(a)
 columns=json.loads(subprocess.check_output([sys.executable,'-B','-c','import batch_manual_edit as e,json;print(json.dumps(e.INPUT_COLUMNS))'],cwd=T,text=True))
 with e.open('w',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,fieldnames=columns,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader();w.writerows(rows)
 cli(e,o,'--batch-recalculate');ed=read(o)
 assert len(rows)==len(ed)==len(cases),(name,len(ed),len(rows))
 return name, {'sha':sha,'obs':{c[0]:{'import':[r[x] for x in ['STATUS','REFERENCE_LIMIT','REASON','EDIT_SPOUSE_ELIGIBILITY_FLAG','EDIT_SPOUSE_DEDUCTION_REFERENCE','EDIT_SPOUSE_INCOME_REFERENCE','EDIT_WARNINGS']],'edit':[u[x] for x in ['STATUS','REFERENCE_LIMIT','REASON']]} for c,r,u in zip(cases,rows,ed)}}
if __name__=='__main__':
 emit()
 with ThreadPoolExecutor(4) as e: result=dict(e.map(run,[(n+'-'+v,n) for n in ('formal','minimal') for v in ('old','new')]))
 (ROOT/'E_G09_REGRESSION.json').write_text(json.dumps(result,indent=2))
 for case,*_ in cases:
  print(case,*[(k,s['obs'][case]['import'][:2],s['obs'][case]['edit'][:2]) for k,s in result.items()][:2])
