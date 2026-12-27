"""Independent Linux synthetic PDF -> importer -> TSV edits, scopes not mixed."""
from pathlib import Path
import csv, json, sys, os, tempfile, hashlib
import fitz
from bulk_salary_only import all_page_rows, REPORT_COLUMNS
from batch_manual_edit import INPUT_COLUMNS, recalculate_file
from withholding_reader import extract
P=Path(__file__).resolve().parent
cases=[ # original gross 6.8m, annual source income 5.02m requires 670k rather than 1.04m
 ('healthy',5020000,670000),('true_bad',5020000,0),('wrong_pos',5020000,670021),
 ('no_code',5020000,None),('empty_box',5020000,''),('unread_box',5020000,'?'),
 ('mask_zero',4890000,0),('mask_pos',4890000,1040000),('mask_absent',4890000,None),
 ('mask_blank',4890000,''),('mask_good',4890000,670000),('mask_nog05',None,1040000),
 ('mask_good_nog05',None,670000)]
def pdf(p):
 font=fitz.Font('cjk').buffer
 with fitz.open() as doc:
  for name,inc,raw in cases:
   page=doc.new_page(width=595,height=842); page.insert_font(fontname='FixtureCJK',fontbuffer=font)
   page.insert_text((45,24), '令和８年分 給与所得の源泉徴収票',fontname='FixtureCJK',fontsize=11)
   for i,(code,v) in enumerate([('G04',6800000),('G05',inc),('G06',1350000),('G08',312900),('G26',680000),('G46',raw),('G47',0)]):
    if v is None:continue
    page.insert_text((47,71+i*24),code,fontsize=10)
    if v!='':page.insert_text((125,71+i*24),str(v),fontsize=10)
  doc.save(p)
def round_(work, rows, phase, edits):
 wire,out=work/f'{phase}.in',work/f'{phase}.out'
 with wire.open('w',encoding='ascii',newline='') as f:
  w=csv.DictWriter(f,INPUT_COLUMNS,delimiter='\t',extrasaction='ignore',lineterminator='\n');w.writeheader()
  for i,row in enumerate(rows):w.writerow({**row,**edits(i)})
 assert recalculate_file(wire,out)==len(rows)
 with out.open(encoding='ascii',newline='') as f:
  rd=csv.DictReader(f,delimiter='\t',strict=True);assert len(rd.fieldnames)==55; rr=list(rd)
 assert [r['PAGE'] for r in rr]==list(map(str,range(1,len(rows)+1)))
 return rr
def show(r):
 return dict(status=r['STATUS'],why=r['REASON'],limit=r['REFERENCE_LIMIT'],basic=r.get('R_SOURCE_BASIC',''),warnings=r.get('EDIT_WARNINGS','') )
def main():
 with tempfile.TemporaryDirectory(dir=P) as s:
  w=Path(s); p=w/'mixed.pdf';pdf(p); source=all_page_rows(p,2026)
  evid=[extract(p,page_number=i+1) for i in range(len(cases))]
  # A source value cannot be reconstructed from edited G05, and no editable G46 exists.
  changed=lambda i:dict(EDIT_SALARY_REFERENCE=5020000,EDIT_TRIAL_DONATION='')
  R=[source];R += [round_(w,R[-1],1,changed)];R += [round_(w,R[-1],2,lambda i:dict(EDIT_SOCIAL_INSURANCE=680001))]; R += [round_(w,R[-1],3,changed)]
  assert len(INPUT_COLUMNS)==35 and not any('BASIC' in x for x in INPUT_COLUMNS)
  for i,(label,inc,g46) in enumerate(cases):
   print(json.dumps(dict(case=label,extracted=[evid[i]['fields'].get('salary_reference'),evid[i]['fields'].get('basic_reference')],originalWarnings=evid[i]['warnings'],source=show(source[i]),edited=[show(rounds[i]) for rounds in R[1:]]),ensure_ascii=False))
if __name__=='__main__':main()
