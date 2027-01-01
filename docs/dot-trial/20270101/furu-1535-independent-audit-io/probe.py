from pathlib import Path
import subprocess,sys,io,contextlib,os,json
from unittest.mock import patch
import pymupdf as f
p=Path(__file__).parent
sys.path.insert(0,sys.argv[1])
import audit_withholding_reconciliation as a, withholding_reader as r
sourcefolder=p.parent/"files-dedicated-base2"
def merged(names):
 with f.open() as d:
  for name in names:
   with f.open(sourcefolder/(name+".pdf")) as one:d.insert_pdf(one)
  return d.tobytes()
cases=[
 ("stable",["ordinary_normal","high_normal","G29_zero"],None),
 ("later_shorter",["ordinary_normal","high_normal","G29_zero"],["ordinary_normal"]),
 ("later_longer",["ordinary_normal","high_normal"],["G29_zero","G29_zero","G29_zero"]),
 ("replace_middle",["ordinary_normal","high_normal","G29_zero"],["ordinary_normal","G29_zero","high_normal"]),
]
results=[]
for label,original,replace in cases:
 file=p/f"{Path(sys.argv[1]).parts[-2]}-{label}.pdf";file.write_bytes(merged(original))
 actual_orig=file.read_bytes();peer=merged(replace) if replace is not None else None
 count0,extract0=r.pdf_page_count,r.extract
 captures=[]
 def count(path,**kwargs):
  captures.append(kwargs.get("pdf_snapshot"));n=count0(path,**kwargs)
  if replace is not None:
   # physical replace after count with a different page population; no writes by audit.
   tmp=file.with_suffix(".replace");tmp.write_bytes(peer);os.replace(tmp,file)
  return n
 def extract(path,**kwargs):
  captures.append(kwargs.get("pdf_snapshot"));return extract0(path,**kwargs)
 s=io.StringIO()
 try:
  with patch.object(r,'pdf_page_count',side_effect=count),patch.object(r,'extract',side_effect=extract),patch.object(sys,'argv',['audit','--input',str(file),'--all-pages']),contextlib.redirect_stdout(s):
   code=a.main()
 except Exception as e:code=type(e).__name__
 result={"label":label,"code":code,"txt":s.getvalue(),"same_snapshot":captures[0] is not None and all(x is captures[0] for x in captures),"source_bytes_preserved":file.read_bytes()==(actual_orig if peer is None else peer)}
 results.append(result)
 print(result)
Path(sys.argv[2]).write_text(json.dumps(results,indent=2))
