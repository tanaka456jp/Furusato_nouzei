from pathlib import Path
import sys,hashlib,json,importlib.metadata as md
import fitz
H=Path(__file__).resolve().parent
old=H.parents[1]/'furu-g20-unassigned-20261225-1635'
sys.path[:0]=[str(old/'a'/sys.argv[1]/'tools'),str(old/'root/prfinal-v3v5/tools'),str(old/'root/combined/tools')]
from test_native_personal_relief import NativePersonalReliefMarks as F
from bulk_salary_only import all_page_rows
import withholding_reader as reader
src=Path(reader.__file__).read_bytes()
blob=hashlib.sha1(b'blob '+str(len(src)).encode()+b'\0'+src).hexdigest()
assert blob=={'candidate':'1a233825ae7525bf5c0f214769200b77e5c0d1a9','v4':'9d1287c6278584489af9dbc1b047fbe165267100'}[sys.argv[1]]
# Vary the printed label/value lane instead of inheriting the fixture's fixed x64 / x128.
cases=[('left-shifted N18','N18',-24,'１名','HOLD',''),('aligned E12','E12',0,'１名','PROVISIONAL',7000),('right-shifted G21','G21',21,'1人','HOLD',''),('minor offset N18','N18',3,'1人','PROVISIONAL',7000),('blank row',None,0,None,'PROVISIONAL',7000),('positive labelled G20','G20',0,'1','PROVISIONAL',0),('orphan only',None,0,'１名','HOLD','')]
p=H/'synthetic_only.pdf'
if not p.is_file():
 with fitz.open() as d:
  for j,(_,tag,dx,val,*__) in enumerate(cases):
   page=d.new_page(width=595.28,height=841.89);put=F._put
   put(page,41,28,'令和８年分 給与所得の源泉徴収票',11)
   lx,vx=78+j,146+j
   for i,(f,v) in enumerate(zip(('G04','G05','G06','G08','G26','G46'),('1440000','700000','1040000','0','0','1040000'))):
    put(page,lx,82+i*23,f,11,'helv');put(page,vx,82+i*23,v,11,'helv')
   if tag:put(page,lx+dx,224,tag,10,'helv')
   if val:put(page,vx,224,val,10)
  p.write_bytes(d.tobytes(garbage=4,deflate=True))
rows=all_page_rows(p,2026)
assert len(rows)==len(cases)
out=[]
for (name,*_,s,lim),r in zip(cases,rows):
 actual=(r['STATUS'],r['REFERENCE_LIMIT']); out.append(dict(case=name,actual=actual,expected=[s,lim],ok=actual==(s,lim)))
print(json.dumps(dict(reader=blob,pdf_sha256=hashlib.sha256(p.read_bytes()).hexdigest(),pdfium=md.version('pypdfium2'),case_count=len(out),pass_count=sum(i['ok'] for i in out),results=out),ensure_ascii=False,indent=2))
if sys.argv[1]=='v4': assert all(i['ok'] for i in out)
