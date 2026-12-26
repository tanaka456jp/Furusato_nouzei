from pathlib import Path
from unittest.mock import patch
import sys,importlib.util,hashlib,contextlib,tempfile
T=Path(__file__).resolve().parents[1]/'b/candidate/tools';sys.path.insert(0,str(T))
import fitz,two_up_withholding as v3
from test_native_personal_relief import NativePersonalReliefMarks as F
from withholding_reader import extract
old_path=T.parents[1]/'comparison_old/tools/two_up_withholding.py';spec=importlib.util.spec_from_file_location('d_prior_two_up',old_path);old=importlib.util.module_from_spec(spec);sys.modules['d_prior_two_up']=old;spec.loader.exec_module(old)
F.setUpClass()
class S(F):
 def _put(self,pg,x,y,text,size=7,font='fixture-cjk'):
  if text=='東京都千代田区' and x<300:
   F._put(pg,x,y,'東京都',7,font);return F._put(pg,x+84,y,'町田市',7,font)
  return F._put(pg,x,y,text,size,font)
with tempfile.TemporaryDirectory() as t,fitz.open() as doc:
 p=doc.new_page(width=841.89,height=595.28);s=S()
 for off,n in [(0,'架空甲'),(418.1,'架空乙')]:s._grid(p,off,n);s._footer(p,off)
 f=Path(t)/'fictional.pdf';f.write_bytes(doc.tobytes())
 for slot in (1,2):
  with patch.dict(sys.modules,{'two_up_withholding':old}):a=extract(f,page_number=slot)
  b=extract(f,page_number=slot)
  diff={key for key in set(a)|set(b) if a.get(key)!=b.get(key)}
  assert diff==({'municipality_hint'} if slot==1 else set()),diff
  print('slot',slot,'keys',len(a),'differing keys',sorted(diff))
