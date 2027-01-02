from pathlib import Path
from tempfile import TemporaryDirectory
import csv,hashlib,json
import fitz
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from audit_withholding_reconciliation import progressive_income_tax
from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
cases=[]
with TemporaryDirectory() as td:
 root=Path(td);pdf=root/'housing.pdf'
 with fitz.open() as d:
  for yr in (2025,2026):
   basic=630000 if yr==2025 else 670000;ded=1000000+basic;tax=progressive_income_tax((5200000-ded)//1000*1000)
   for possible in (129000,450000):
    for style in ('correct','wrong_used_low1000','wrong_used_high1000','wrong_used_low10000'):
     used=min(possible,tax)
     if style=='wrong_used_low1000':used-=1000
     elif style=='wrong_used_high1000':used+=1000
     elif style=='wrong_used_low10000':used-=10000
     expected=((tax-used)*1021//100000)*100
     withheld=max(0,expected)
     name=f'{yr}-{possible}-{style}';cases.append((name,style,used,withheld))
     p=d.new_page(width=595,height=842)
     def put(x,y,t):p.insert_text((x,y),str(t),fontname='japan' if not str(t).isascii() else 'helv',fontsize=9)
     put(55,35,f'令和{yr-2018}年分 給与所得の源泉徴収票')
     for n,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(7000000,5200000,ded,withheld,1000000,basic))):
      put(52,62+n*24,k);put(128,62+n*24,v)
     for n,(k,v) in enumerate(zip(('G29','G35','G36'),(used,1,possible))):
      put(52,224+n*35,k);put(128,224+n*35,v)
     for x,v in zip((52,85,121,151,180),('N01','令和','6','1','1')):put(x,355,v)
  d.save(pdf)
 hash0=hashlib.sha256(pdf.read_bytes()).hexdigest()
 def read(p):
  with p.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
 out=root/'out.tsv';write_batch_bridge(all_page_rows(pdf,2026),out)
 stages=[]
 for i in range(3):
  rows=read(out);stages.append({k[0]:[r['STATUS'],r['REFERENCE_LIMIT'],r['REASON'],r['EDIT_WARNINGS'],r['EDIT_INCOME_TAX_WITHHELD'],r['FILING_LIMIT'],any(r[j] for j in REPORT_COLUMNS)] for k,r in zip(cases,rows)})
  if i==2:break
  inp=root/f'edit{i}.tsv';out=root/f'out{i}.tsv'
  with inp.open('x',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,extrasaction='ignore',delimiter='\t');w.writeheader();w.writerows(rows)
  if i==0:
   data=read(inp)
   for ((name,style,used,withheld),row) in zip(cases,data):
    if style.startswith('wrong_used'):
     yr,possible,_=name.split('-',2);yr=int(yr);possible=int(possible)
     basic=630000 if yr==2025 else 670000;tax=progressive_income_tax((5200000-(1000000+basic))//1000*1000)
     row['EDIT_MORTGAGE_CREDIT']=str(min(possible,tax))
   with inp.open('w',encoding='ascii',newline='') as f:
    w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,extrasaction='ignore',delimiter='\t');w.writeheader();w.writerows(data)
  initial=inp.read_bytes();recalculate_file(inp,out);assert inp.read_bytes()==initial
 assert hashlib.sha256(pdf.read_bytes()).hexdigest()==hash0
 res={}
 for i,(name,style,used,withheld) in enumerate(cases):
  evidence=extract(pdf,page_number=i+1);ref=make_automatic_reference(evidence,2026)
  res[name]={'style':style,'source_reason':ref.get('reason'),'observed_g29':evidence['fields'].get('mortgage_credit'),'observed_g08':evidence['fields'].get('income_tax_withheld'),'stages':[stage[name] for stage in stages]}
 print(json.dumps(res,ensure_ascii=False,indent=2))
