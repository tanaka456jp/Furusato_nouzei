from pathlib import Path
import tempfile,subprocess,sys,json
import fitz
ROOT=Path(__file__).resolve().parent;P=ROOT.parent/'furu-jan2-2035-b'
worker=r"""
import sys,json,pypdfium2 as pdf
sys.path.insert(0,sys.argv[1])
from two_up_withholding import _name_edge_conflict
p=pdf.PdfDocument(sys.argv[2]);q=p[0];t=q.get_textpage()
print(json.dumps(dict(chars=t.count_chars(),flag=_name_edge_conflict(t,q.get_height(),0))))
"""
results=[]
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td)
 for n in (20,255,256,257,320):
  f=d/f'{n}.pdf'
  with fitz.open() as doc:
   q=doc.new_page(width=841.89,height=595.28)
   q.insert_text((266,85),'A'*n,fontname='helv',fontsize=.4)
   doc.save(f)
  for lane in ('f','m'):
   values={}
   for v in ('v2','v3'):
    r=subprocess.run([sys.executable,'-c',worker,str(P/lane/v/'tools'),str(f)],capture_output=True,text=True)
    if r.returncode:raise RuntimeError(r.stderr)
    values[v]=json.loads(r.stdout)
   print(lane,n,values,flush=True)
   assert values['v2']['chars']==n and values['v3']['chars']==n
   assert not values['v2']['flag'] and values['v3']['flag']==(n>256)
   results.append(dict(lane=lane,n=n,values=values))
(ROOT/'b_cap_independent.json').write_text(json.dumps(results))
