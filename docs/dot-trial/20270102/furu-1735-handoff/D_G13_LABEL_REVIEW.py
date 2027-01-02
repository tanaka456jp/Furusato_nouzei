from pathlib import Path
from tempfile import TemporaryDirectory
import csv,hashlib,json,itertools
import fitz
from withholding_reader import extract
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
from audit_withholding_reconciliation import progressive_income_tax
CASES=[
 ('no_box_positive_label',False,None,'配偶者（特別）控除の額：380,000 円'),
 ('zero_positive_label',False,0,'配偶者(特別)控除の額:380000'),
 ('no_box_zero_label',False,None,'配偶者（特別）控除の額：０円'),
 ('zero_label_equal',False,0,'配偶者(特別)控除の額:0 円'),
 ('blank_caption',False,None,'配偶者（特別）控除の額：円'),
 ('empty_caption',False,0,'配偶者(特別)控除の額:'),
 ('no_separator',False,0,'配偶者（特別）控除の額'),
 ('unrecognized_other_label',False,0,'配偶者等控除の額：380000'),
 ('zero_malformed_comma',False,0,'配偶者（特別）控除の額：38,00'),
 ('zero_unreadable',False,0,'配偶者(特別)控除の額:X'),
 ('good_spouse_same_label',True,380000,'配偶者（特別）控除の額：３８０,０００円'),
 ('good_spouse_zero_label',True,380000,'配偶者(特別)控除の額:0'),
 ('good_spouse_other_label',True,380000,'配偶者（特別）控除の額：390000 円'),
 ('good_spouse_bad_label',True,380000,'配偶者(特別)控除の額:38万'),
 ('good_spouse_caption_only',True,380000,'配偶者（特別）控除の額：'),
 ('good_spouse_no_label',True,380000,None),
 ('conflicting_multiple',True,380000,['配偶者（特別）控除の額：380000円','配偶者(特別)控除の額:150000']),
 ('same_multiple',True,380000,['配偶者（特別）控除の額：380000円','配偶者(特別)控除の額:380000']),
]
font=fitz.Font('cjk').buffer
with TemporaryDirectory() as td:
 root=Path(td);pdf=root/'g13.pdf';keys=[]
 with fitz.open() as doc:
  for yr,(tag,spouse,coded,label) in itertools.product([2025,2026],CASES):
   keys.append((yr,tag));p=doc.new_page(width=595,height=842);p.insert_font(fontname='FixtureCJK',fontbuffer=font)
   def put(x,y,v):
    t=str(v);p.insert_text((x,y),t,fontname='FixtureCJK' if not t.isascii() else 'helv',fontsize=10)
   basic=630000 if yr==2025 else 670000;ded=1000000+basic+(380000 if spouse else 0)
   tax=progressive_income_tax((5200000-ded)//1000*1000);withheld=tax*1021//100000*100
   put(50,25,f'令和{yr-2018}年分 給与所得の源泉徴収票')
   for i,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),(7000000,5200000,ded,withheld,1000000,basic))):
    put(50,55+i*25,k);put(115,55+i*25,v)
   if coded is not None:put(50,225,'G13');put(115,225,coded)
   if spouse:
    put(50,255,'G09');put(115,255,1);put(50,285,'G43');put(115,285,0)
   if label is not None:
    for i,line in enumerate(label if isinstance(label,list) else [label]):put(50,345+i*25,line)
  doc.save(pdf,garbage=4,deflate=True)
 before=pdf.read_bytes();out=root/'first.tsv';write_batch_bridge(all_page_rows(pdf,2026),out)
 def read(path):
  with path.open(encoding='ascii',newline='') as f:return list(csv.DictReader(f,delimiter='\t'))
 stages=[]
 for i in range(3):
  rows=read(out);stages.append({f'{k[0]}-{k[1]}':[r['STATUS'],r['REFERENCE_LIMIT'],r['REASON'],r['EDIT_WARNINGS'],r['FILING_LIMIT'],any(r[j] for j in REPORT_COLUMNS)] for k,r in zip(keys,rows,strict=True)})
  if i==2:break
  inp=root/f'edit{i}.tsv';out=root/f'out{i}.tsv'
  with inp.open('x',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',extrasaction='ignore');w.writeheader();w.writerows(rows)
  src=inp.read_bytes();recalculate_file(inp,out);assert inp.read_bytes()==src
 assert pdf.read_bytes()==before
 result={}
 for i,(yr,tag) in enumerate(keys):
  e=extract(pdf,page_number=i+1);k=f'{yr}-{tag}'
  result[k]={'field':e['fields'].get('spouse_deduction_reference'),'warnings':e['warnings'],'stages':[s[k] for s in stages]}
 print(json.dumps(result,ensure_ascii=False,indent=2))
