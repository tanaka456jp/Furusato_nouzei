import pathlib,sys,tempfile,json,csv
import pymupdf as fitz
sys.path.insert(0,str(pathlib.Path(sys.argv[1]).resolve()))
from bulk_salary_only import all_page_rows
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
ans=[]
with tempfile.TemporaryDirectory() as d:
 d=pathlib.Path(d);p=d/'test.pdf'
 with fitz.open() as doc:
  for life in (None,0,1,10000,50000):
   pg=doc.new_page(width=595,height=842)
   pg.insert_text((50,50),'令和8年分 給与所得の源泉徴収票',fontname='japan',fontsize=10)
   fields=[('G04',7000000),('G05',5200000),('G06',1670000),('G08',284500),('G26',1000000),('G46',670000)]
   if life is not None:fields.append(('G27',life))
   for i,(code,v) in enumerate(fields):
    pg.insert_text((50,100+i*25),code,fontsize=8);pg.insert_text((110,100+i*25),str(v),fontsize=12)
  doc.save(p)
 rows=all_page_rows(p,2026)
 for s in rows:ans.append(dict(first=[s['STATUS'],s['REASON'],s['REFERENCE_LIMIT'],s['EDIT_WARNINGS']]))
 for step in range(2):
  ip=d/(str(step)+'.in.tsv');op=d/(str(step)+'.out.tsv')
  if step==1:
   for r in rows:r['EDIT_SALARY_GROSS']='7001112';r['EDIT_SALARY_REFERENCE']='5201000'
  with ip.open('w',encoding='ascii',newline='') as f:
   writer=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore',lineterminator='\n');writer.writeheader();writer.writerows(rows)
  recalculate_file(ip,op)
  with op.open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
  for a,s in zip(ans,rows):a[str(step)]=[s['STATUS'],s['REASON'],s['REFERENCE_LIMIT'],s['EDIT_WARNINGS']]
assert all(a['0'][0]=='HOLD' for a in ans)
assert [a['1'][0] for a in ans]==['PROVISIONAL','PROVISIONAL','HOLD','HOLD','HOLD'],ans
print(json.dumps(ans,ensure_ascii=False,indent=2))
