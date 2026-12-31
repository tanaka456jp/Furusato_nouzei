import csv,sys,hashlib,json,tempfile,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import fitz
C=Path(__file__).resolve().parent;B=C.parent/'furu-31-1235-relief-b'
modes=[('original',{}),('G43-delete',{'EDIT_SPOUSE_INCOME_REFERENCE':''}),('G13-enter0',{'EDIT_SPOUSE_DEDUCTION_REFERENCE':'0'}),('G13-enter380k',{'EDIT_SPOUSE_DEDUCTION_REFERENCE':'380000'}),('G43-delete-and-G13-zero',{'EDIT_SPOUSE_INCOME_REFERENCE':'','EDIT_SPOUSE_DEDUCTION_REFERENCE':'0'}),('G09-affirm',{'EDIT_SPOUSE_ELIGIBILITY_FLAG':'1'})]
with tempfile.TemporaryDirectory() as td:
 td=Path(td);p=td/'residual.pdf'
 with fitz.open(C/'zero43.pdf') as big, fitz.open() as d:d.insert_pdf(big,from_page=17,to_page=17);d.save(p)
 def run(lane):
  T=(B/lane/'tools').resolve();o=td/(lane.replace('/','-')+'-i.tsv');e=td/(lane.replace('/','-')+'-e.tsv');r=td/(lane.replace('/','-')+'-r.tsv')
  extra=['--batch-bridge','--batch-target-year','2026']
  def cli(x,y,*opts):subprocess.run([sys.executable,'-B',str(T/'withholding_reader.py'),'--input',str(x),'--output',str(y),*opts],check=True,capture_output=True)
  cli(p,o,*extra)
  with o.open(encoding='utf-8-sig') as f:row=next(csv.DictReader(f,delimiter='\t'))
  cols=json.loads(subprocess.check_output([sys.executable,'-B','-c','import json,batch_manual_edit as e;print(json.dumps(e.INPUT_COLUMNS))'],cwd=T,text=True))
  with e.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=cols,extrasaction='ignore',delimiter='\t',lineterminator='\n');w.writeheader()
   for i,(n,patch) in enumerate(modes,1):w.writerow({**row,**patch,'PAGE':i})
  cli(e,r,'--batch-recalculate')
  with r.open(encoding='utf-8-sig') as f:out=list(csv.DictReader(f,delimiter='\t'))
  return lane,dict(original=[row[k] for k in ('STATUS','REFERENCE_LIMIT','REASON','EDIT_WARNINGS')],scenarios={n:[v[x] for x in ('STATUS','REFERENCE_LIMIT','REASON')] for (n,_),v in zip(modes,out)})
 with ThreadPoolExecutor(4) as ex:out=dict(ex.map(run,['dedicated','formal','zero-stage/dedicated','zero-stage/formal']))
 print(json.dumps(out,indent=2));(C/'G43_EDIT_RISK.json').write_text(json.dumps(out,ensure_ascii=False,indent=2))
