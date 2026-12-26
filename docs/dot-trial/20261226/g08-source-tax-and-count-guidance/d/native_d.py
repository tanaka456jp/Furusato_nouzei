import sys,json,itertools,tempfile,csv
from pathlib import Path
from unittest.mock import patch
from test_native_personal_relief import NativePersonalReliefMarks as F
from withholding_reader import extract
from bulk_salary_only import all_page_rows,native_hold_reason,write_batch_bridge
from automatic_slip_reference import make_automatic_reference
F.setUpClass()
results={}
def rcode(rec):
 f=rec['fields'];r=make_automatic_reference(rec,2026)
 return [f.get('income_tax_withheld'),r.get('status'),r.get('limit'),sorted(rec.get('warnings',[]))]
def one(tmp):
 cases=[]
 for v in ('0','41,300'):
  for variant in ('bare','trailing-yen','mixed-sign','duplicated-anchor','enclosed-in-parens','unrelated-E','unrelated-L','unrelated-N','unknown-suffix','colliding-fragment'):
   cases.append((v,variant))
 pth=tmp/'one.pdf'
 with F.fitz.open() as d:
  for v,variant in cases:
   p=d.new_page(width=595.28,height=841.89)
   F._put(p,50,24,'令和８年分 給与所得の源泉徴収票',11)
   vals=(1440000,700000,1040000,v,0,1040000) if v=='0' else (3200000,2160000,1350000,v,310000,1040000)
   for i,(g,val) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),vals)):
    y=50+25*i;F._put(p,50,y,g,11,'helv');F._put(p,110,y,str(val),11,'helv')
    if g!='G08':continue
    extra={'bare':[],'trailing-yen':[(153,'円')],'mixed-sign':[(96,'+'),(90,'-')],'duplicated-anchor':[(232,'G08'),(290,v)],'enclosed-in-parens':[(94,'('),(153,')')],'unrelated-E':[(160,'E12'),(195,'42')],'unrelated-L':[(160,'L12'),(195,'42')],'unrelated-N':[(160,'N12'),(195,'42')],'unknown-suffix':[(154,'?')],'colliding-fragment':[(148,'0')]}[variant]
    for x,t in extra:F._put(p,x,y,t,11,'fixture-cjk' if t=='円' else 'helv')
  d.save(pth)
 rows=all_page_rows(pth,2026)
 for i,(v,var) in enumerate(cases):
  r=extract(pth,page_number=i+1)
  results[v+'/'+var]=rcode(r)+[[rows[i][k] for k in ('STATUS','REASON','SOURCE_TAX','REFERENCE_LIMIT')]]
def two(tmp):
 f=F()
 for side in (0,1):
  for mode,filla,strokea,zero in [(0,1,1,1),(0,1,1,0),(3,1,1,0),(3,1,1,1),(7,1,1,0),(0,0,1,0),(1,1,0,0),(1,0,1,0),(2,0,0,1),(2,1,0,0),(4,1,0,0),(5,0,1,0),(6,0,0,0),(6,0,1,0)]:
   pth=tmp/'two.pdf'
   with F.fitz.open() as d:
    p=d.new_page(width=841.89,height=595.28)
    for s,dx in enumerate((0,418.1)):
     def writer(page,x,y,t,sz,font):
      if s==side and zero: t={'3200000':'2000000','2160000':'1260000','1350000':'1260000','310000':'220000','41300':'0'}.get(t,t)
      if s==side and x==355+dx and y==121:
       return page.insert_text((x,y),t,fontname=font,fontsize=sz,render_mode=mode,fill_opacity=filla,stroke_opacity=strokea)
      return F._put(page,x,y,t,sz,font)
     with patch.object(f,'_put',side_effect=writer):f._grid(p,dx,('試験甲','試験乙')[s])
    d.save(pth)
   rows=all_page_rows(pth,2026);e=extract(pth,page_number=side+1)
   results['/'.join(map(str,(side,mode,filla,strokea,zero)))]=[e['fields'].get('income_tax_withheld'),e['warnings'],[[r['STATUS'],r['REFERENCE_LIMIT'],r['SOURCE_TAX']] for r in rows]]
def rationale(tmp):
 import itertools
 w=['UNSUPPORTED_NATIVE_UNASSIGNED_COUNT','UNSUPPORTED_G20_UNPARSED_COUNT','INVALID_MULTIFORM_under16_count','UNKNOWN_PRIVATE_LABEL','UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW']
 for fmt in ('PDF_TEXT','PDF_PAGE_SELECTED','SCAN_OCR','STRUCTURED_JSON'):
  for seq in itertools.product(w,repeat=3):
   s=native_hold_reason({'format':fmt,'warnings':list(seq)})
   key='/'.join([fmt,*[str(w.index(x)) for x in seq]])
   assert 'PRIVATE' not in s
   results[key]=s
 for code in ('PDF_G20_COUNT_REVIEW','PDF_COUNT_BOX_REVIEW'):
  for st,lim in itertools.product(['PROVISIONAL','HOLD'],['',7000]):
   f=tmp/'out'; f.write_bytes(b'PREVIOUS')
   try:write_batch_bridge([{'PAGE':1,'STATUS':st,'REASON':code,'REFERENCE_LIMIT':lim}],f);res='ok'
   except ValueError as e:
    res=str(e);assert f.read_bytes()==b'PREVIOUS'
   results[code+'/'+st+'/'+str(lim)]=res
with tempfile.TemporaryDirectory() as td: {'one':one,'two':two,'reason':rationale}[sys.argv[1]](Path(td))
print(json.dumps(results,ensure_ascii=False,sort_keys=True))
