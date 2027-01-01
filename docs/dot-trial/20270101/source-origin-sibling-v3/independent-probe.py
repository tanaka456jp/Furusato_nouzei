from pathlib import Path
import sys, tempfile, csv, json, hashlib, copy, re, subprocess
P=Path(__file__).resolve().parent
sys.path.insert(0,str(P/'base/tools'))
import fitz
from bulk_salary_only import all_page_rows
from recipient_name import encode, decode
from batch_manual_edit import INPUT_COLUMNS, recalculate_file

# Independent real PDF fixtures - generated from synthetic tax-like fields.
# Names edited later using synthetic valid/invalid values; no real source data.
CASES=[
 ('clean',[3600000,2440000,1350000,55600,310000,1040000],None),
 ('printed-deduction-mismatch',[3600000,2440000,1730000,36200,310000,1040000],0),
 ('clean-sibling',[3200000,2160000,1350000,41300,310000,1040000],None),
 ('basic-mismatch',[3600000,2440000,1350000,55600,310000,1],None),
]

def build_pdf(path):
 with fitz.open() as doc:
  for label,values,spouse in CASES:
   page=doc.new_page(width=595,height=842)
   page.insert_font(fontname='CJK',fontbuffer=fitz.Font('cjk').buffer)
   page.insert_text((50,25),'令和８年分 給与所得の源泉徴収票',fontname='CJK',fontsize=11)
   for y,(k,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),values),2):
    page.insert_text((50,y*25),k,fontname='helv',fontsize=11)
    page.insert_text((115,y*25),str(v),fontname='helv',fontsize=11)
   if spouse is not None:
    page.insert_text((50,225),'G09',fontname='helv',fontsize=11)
    page.insert_text((115,225),str(spouse),fontname='helv',fontsize=11)
  doc.save(path,garbage=4,deflate=True)

def actual_cli(source_rows, directory, name, warning_mutation=None):
    path=directory/(name+'.tsv'); result=directory/(name+'-out.tsv')
    wire=[{k:row[k] for k in INPUT_COLUMNS} for row in source_rows]
    for i,row in enumerate(wire):row['RECIPIENT_NAME_HEX']=encode('架空入力'+('甲','乙','丙','丁')[i])
    if warning_mutation=='erase':wire[1]['EDIT_WARNINGS']=''
    if warning_mutation=='swap':wire[1]['EDIT_WARNINGS']=wire[0]['EDIT_WARNINGS']
    with path.open('w',encoding='ascii',newline='') as stream:
      writer=csv.DictWriter(stream,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n'); writer.writeheader();writer.writerows(wire)
    # Actual existing batch recalc product API; no Excel or mocked tax logic.
    proc=subprocess.run([sys.executable,str(P/'base/tools/withholding_reader.py'),'--input',str(path),'--output',str(result),'--batch-recalculate'],capture_output=True,text=True,timeout=30)
    assert proc.returncode==0 and proc.stdout.strip()=='BATCH_RECALCULATED_PROVISIONAL',(proc.returncode,proc.stdout,proc.stderr)
    with result.open('r',encoding='ascii',newline='') as stream:rows=list(csv.DictReader(stream,delimiter='\t'))
    return [{k:r[k] for k in ('PAGE','REFERENCE_LIMIT','STATUS','REASON','EDIT_WARNINGS')} for r in rows]

with tempfile.TemporaryDirectory(prefix='furu_1235_synthetic_') as tmp:
 directory=Path(tmp);pdf=directory/'fictional-slips.pdf';build_pdf(pdf);digest=hashlib.sha256(pdf.read_bytes()).hexdigest()
 bridge=directory/'import.tsv'
 proc=subprocess.run([sys.executable,str(P/'base/tools/withholding_reader.py'),'--input',str(pdf),'--output',str(bridge),'--batch-bridge','--batch-target-year','2026'],capture_output=True,text=True,timeout=30)
 assert proc.returncode==0 and proc.stdout.strip()=='BATCH_ROWS_READY',(proc.returncode,proc.stdout,proc.stderr)
 with bridge.open('r',encoding='ascii',newline='') as stream:source=list(csv.DictReader(stream,delimiter='\t'))
 assert len(source)==4
 assert hashlib.sha256(pdf.read_bytes()).hexdigest()==digest
 actual={n:actual_cli(source,directory,n,mutation) for n,mutation in (('normal',None),('erase','erase'),('swap','swap'))}
 for n,limits in {'normal':['41000','','34000',''],'erase':['41000','41000','34000',''],'swap':['41000','41000','34000','']}.items():
  assert [r['REFERENCE_LIMIT'] for r in actual[n]]==limits
  assert actual[n][3]['REASON']=='EDIT_SOURCE_REIMPORT_REQUIRED'
 print(json.dumps({'synthetic_pdf_pages':len(source),'untouched_pdf_hash':digest,'imported':[{k:r[k] for k in ('PAGE','REFERENCE_LIMIT','STATUS','REASON','EDIT_FORMAT','EDIT_WARNINGS')} for r in source],'recalculation':actual},ensure_ascii=False,indent=2))
