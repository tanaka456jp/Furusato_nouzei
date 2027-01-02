"""Independent synthetic native PDFium + no-edit TSV probe. Usage: python housing_probe.py TOOLSDIR OUT.json"""
import sys,os,json,pathlib,csv,itertools,io
import pymupdf as fitz
root=pathlib.Path(__file__).parent; tools=pathlib.Path(sys.argv[1]).resolve(); out=pathlib.Path(sys.argv[2])
files=root/'housing';files.mkdir(exist_ok=True)
sys.path.insert(0,str(tools))
from withholding_reader import extract
from bulk_salary_only import all_page_rows
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
kinds=('sole_native','sole_native_near','sole_caption','sole_caption_far','sole_remote','sole_near_field_left','sole_no_number','sole_unit_only','sole_zero','sole_negative','sole_wrongunit','exact_zero','exact_positive','exact_remark','ordinary')
cases=list(itertools.product(('G35','G36'),('ordinary','housing'),kinds))
def page(doc,case):
 tag,context,kind=case
 p=doc.new_page(width=595,height=842)
 def put(x,y,s,fs=8):
  p.insert_text((x,y),str(s),fontsize=fs,fontname='japan' if any(ord(a)>127 for a in str(s)) else 'helv')
 put(59,60,'令和8年分',12);put(245,62,'給与所得の源泉徴収票',11)
 put(50,90,'支払を受ける者');put(50,120,'氏名');put(77,120,'E03',7);put(110,120,'合成匿名',10)
 series=[('G04',7000000),('G05',5200000),('G06',1670000),('G08',0),('G26',1000000),('G46',670000)] if context=='housing' else [('G04',3200000),('G05',2160000),('G06',1350000),('G08',41300),('G26',310000),('G46',1040000)]
 for i,(key,val) in enumerate(series):put(50,150+i*25,key);put(110,150+i*25,str(val),12)
 amount=1 if tag=='G35' else 300000
 if context=='housing':
  put(50,339,'G29');put(110,339,'278500',12)
  other='G36' if tag=='G35' else 'G35';put(50,379 if tag=='G35' else 359,other);put(110,379 if tag=='G35' else 359,'300000' if other=='G36' else '1',12)
  for x,t in zip([50,83,119,147,175],['N01','令和','6','1','1']):put(x,470,t,10)
 y=359 if tag=='G35' else 379
 if kind=='ordinary':pass
 elif kind=='sole_caption':
  put(28,y,'摘要',6);put(50,y,tag+'ABCDE');put(180,y,str(amount),12)
 elif kind=='sole_caption_far':
  put(5,y,'摘要',6);put(50,y,tag+'ABCDE');put(180,y,str(amount),12)
 elif kind=='sole_remote':
  put(260,y,tag+'ABCDE');put(355,y,str(amount),12)
 elif kind=='sole_near_field_left':
  # same row exact G code fences the later free fragment (value belongs other field)
  put(50,y,tag+'ABCDE');put(100,y,'G43');put(170,y,str(amount),12)
 elif kind=='exact_remark':
  put(50,y,tag);put(110,y,str(amount),12);put(200,y,'摘要');put(244,y,tag+'ABCDE')
 elif kind in ('exact_zero','exact_positive'):
  put(50,y,tag);put(110,y,'0' if kind=='exact_zero' else str(amount),12)
 else:
  x=58 if kind=='sole_native_near' else 50;put(x,y,tag+'ABCDE')
  if kind=='sole_unit_only':put(180,y,'回' if tag=='G35' else '円')
  elif kind=='sole_zero':put(180,y,'0',12)
  elif kind=='sole_negative':put(174,y,'-');put(190,y,str(amount),12)
  elif kind=='sole_wrongunit':put(180,y,str(amount),12);put(225,y,'人')
  elif kind!='sole_no_number':put(180,y,str(amount),12)
 put(50,620,'SYNTHETIC ONLY',10)
pdf=files/'matrix_strip20.pdf'
if not pdf.exists():
 with fitz.open() as d:
  for case in cases:page(d,case)
  d.save(pdf)
rows=all_page_rows(pdf,target_year=2026)
assert len(rows)==len(cases)
ans=[dict(case=list(c)) for c in cases]
for idx in range(3):
 for r,v in zip(rows,ans):v['stage'+str(idx)]={k:r.get(k) for k in ('STATUS','REFERENCE_LIMIT','REASON','EDIT_WARNINGS','EDIT_MORTGAGE_CREDIT','EDIT_MORTGAGE_CLAIM_COUNT','EDIT_MORTGAGE_POSSIBLE_CREDIT')}
 if idx<2:
  ip=out.with_suffix('.'+str(idx)+'.in.tsv');op=out.with_suffix('.'+str(idx)+'.out.tsv')
  if op.exists():op.unlink()
  with ip.open('w',encoding='ascii',newline='') as fo:
   w=csv.DictWriter(fo,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n',extrasaction='ignore');w.writeheader();w.writerows(rows)
  recalculate_file(ip,op)
  with op.open(encoding='utf-8-sig',newline='') as fi:rows=list(csv.DictReader(fi,delimiter='\t'))
out.write_text(json.dumps(ans,ensure_ascii=False,indent=2))
print(len(ans))
