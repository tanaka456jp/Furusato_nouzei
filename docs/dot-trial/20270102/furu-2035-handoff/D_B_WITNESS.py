from pathlib import Path
import tempfile,json,sys,subprocess
import fitz
ROOT=Path(__file__).resolve().parent
P=ROOT.parent/'furu-jan2-2035-b'
sys.path.insert(0,str(P/'f/base/tools'))
from test_native_personal_relief import NativePersonalReliefMarks
fix=NativePersonalReliefMarks();fix.setUpClass()
worker=r"""
import sys,json
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,sys.argv[1])
from bulk_salary_only import all_page_rows
from withholding_reader import extract
import two_up_withholding as mod
p=Path(sys.argv[2])
before=all_page_rows(p,2026)
with patch.object(mod,'_name_edge_conflict',side_effect=RuntimeError('synthetic ownership probe')):
 after=all_page_rows(p,2026)
print(json.dumps([before,after],ensure_ascii=False))
"""
res=[]
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td);p=d/'synthetic.pdf'
 with fitz.open() as doc:
  q=doc.new_page(width=841.89,height=595.28)
  for side in (0,1):fix._grid(q,side*418.1,'合成甲乙' if side==0 else '合成丙丁')
  doc.save(p)
 for lane in ('f','m'):
  proc=subprocess.run([sys.executable,'-c',worker,str(P/lane/'v2/tools'),str(p)],capture_output=True,text=True)
  if proc.returncode:raise RuntimeError(proc.stderr)
  a,b=json.loads(proc.stdout);res.append(dict(lane=lane,before=a,after=b))
  print(lane,[(x.get('STATUS'),x.get('RECIPIENT_NAME_HEX')) for x in a],[(x.get('STATUS'),x.get('RECIPIENT_NAME_HEX')) for x in b])
(ROOT/'b_edge_witness_failure.json').write_text(json.dumps(res,ensure_ascii=False))
