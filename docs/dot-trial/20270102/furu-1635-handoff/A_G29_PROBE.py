"""Actual synthetic native housing tax source mismatch no-edit replay."""
import fitz,csv,json
from pathlib import Path
from tempfile import TemporaryDirectory
from bulk_salary_only import all_page_rows,write_batch_bridge
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
with TemporaryDirectory() as td:
 root=Path(td);p=root/'sample.pdf'
 cases=[('good',0,278500,300000),('tax100',100,278500,300000),('tax3000',3000,278500,300000),('tax280000',280000,278500,300000),('wrong_used',0,10000,300000),('fullused_good',284300,0,300000)]
 with fitz.open() as doc:
  for name,tax,used,possible in cases:
   page=doc.new_page(width=595,height=842)
   def put(x,y,v,size=9):
    v=str(v);page.insert_text((x,y),v,fontsize=size,fontname='japan' if not v.isascii() else 'helv')
   put(55,62,'令和8年分',12);put(243,63,'給与所得の源泉徴収票',12)
   for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(7000000,5200000,1670000,tax,1000000,670000))):
    put(50,147+i*25,k);put(115,147+i*25,v,12)
   put(50,335,'G29');put(115,335,used,12);put(50,375,'G35');put(115,375,1,12);put(50,410,'G36');put(115,410,possible,12)
   for x,v in zip((50,83,119,147,175),('N01','令和','6','1','1')):put(x,465,v,10)
  doc.save(p)
 rows=all_page_rows(p,2026)
 for i,(c,row) in enumerate(zip(cases,rows)):
  e=extract(p,page_number=i+1);a=make_automatic_reference(e,2026)
  print(c[0],a['status'],a.get('reason'),row['STATUS'],row['REASON'],row['EDIT_WARNINGS'],row['REFERENCE_LIMIT'])
 wire=root/'import.tsv';write_batch_bridge(rows,wire)
 with wire.open(encoding='ascii',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
 for stage in range(2):
  q=root/f'edit{stage}';out=root/f'out{stage}'
  with q.open('x',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
  recalculate_file(q,out)
  with out.open(encoding='ascii',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
  print('replay',stage,[(r['STATUS'],r['REASON'],r['REFERENCE_LIMIT']) for r in rows])
 wrong=rows[4]
 assert wrong["STATUS"]=="HOLD" and wrong["REFERENCE_LIMIT"]==""
 assert "INVALID_EDITOR_G29_RECONCILE_2026" in wrong["EDIT_WARNINGS"]
 wrong["EDIT_MORTGAGE_CREDIT"]="278500"
 for seq in range(2):
  q=root/f'corrected{seq}.tsv';out=root/f'corrected-out{seq}.tsv'
  with q.open('x',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
  recalculate_file(q,out)
  with out.open(encoding='ascii',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'));wrong=rows[4]
  assert wrong["STATUS"]=="PROVISIONAL" and wrong["REFERENCE_LIMIT"]=="109000" and "INVALID_EDITOR_G29_RECONCILE_2026" in wrong["EDIT_WARNINGS"]
  print("explicit corrected",seq,wrong["STATUS"],wrong["REFERENCE_LIMIT"])
 wrong["EDIT_MORTGAGE_CREDIT"]="10000"
 q=root/'undo.tsv';out=root/'undo-out.tsv'
 with q.open('x',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
 recalculate_file(q,out)
 with out.open(encoding='ascii',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'));wrong=rows[4]
 assert wrong["STATUS"]=="HOLD" and wrong["REFERENCE_LIMIT"]==""
 print("undo correction HOLD")
