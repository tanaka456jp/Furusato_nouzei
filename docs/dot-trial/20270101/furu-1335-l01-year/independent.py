"""Actual invented one-person PDF pages: displayed L01 vs unrelated remarks."""
from pathlib import Path
from tempfile import TemporaryDirectory
import fitz
from withholding_reader import extract,write_bridge
from bulk_salary_only import all_page_rows
import json
def make(path,mode):
 with fitz.open() as d:
  p=d.new_page(width=595,height=842)
  def put(x,y,text,sz=12):p.insert_text((x,y),text,fontsize=sz,fontname='japan' if any(ord(c)>127 for c in text) else 'helv')
  put(66,58,'L01',7);put(210,60,'給与所得の源泉徴収票',11)
  year='7' if mode=='oldyear' else '8'
  if mode in ('fused','oldyear'):put(84,60,'令和'+year+'年分')
  else:
   put(84,60,'令和')
   if mode=='split':put(123,60,year)
   if mode=='fullwidth':put(123,59,'８')
   if mode=='bad':put(123,60,'?')
   if mode=='splitdigit':put(115,60,'0');put(128,60,'8')
   if mode=='mixed':put(115,60,'X',7);put(130,60,'8')
   put(155,60,'年分')
  put(40,100,'支払を受ける者',8);put(40,125,'氏名',8);put(67,125,'E03',7);put(110,125,'合成例',10)
  for i,(key,val) in enumerate((('G04',3200000),('G05',2160000),('G06',1350000),('G08',41300),('G26',310000),('G46',1040000))):
   put(52,155+i*24,key,8);put(111,155+i*24,str(val))
  put(57,550,'確認メモ：令和'+year+'年分',12)
  d.save(path)
results={}
with TemporaryDirectory() as tmp:
 p=Path(tmp)
 for mode in ('fused','split','fullwidth','oldyear','blank','bad','splitdigit','mixed'):
  path=p/(mode+'.pdf');make(path,mode)
  a=extract(path);row=all_page_rows(path,target_year=2026)[0]
  results[mode]={'year':a['year'],'status':a['status'],'warnings':a['warnings'],'bulk':row['STATUS'],'amount':row.get('REFERENCE_LIMIT'),'gross':a['fields'].get('salary_gross')}
print(json.dumps(results,ensure_ascii=False))
