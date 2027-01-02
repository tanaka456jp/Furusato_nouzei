from pathlib import Path
import json,sys,tempfile,subprocess,copy
from unittest.mock import patch
import fitz
ROOT=Path(__file__).resolve().parent
p=ROOT.parent/'furu-jan2-2035-b'
sys.path.insert(0,str(p/'f/base/tools'))
from test_native_personal_relief import NativePersonalReliefMarks
fix=NativePersonalReliefMarks();fix.setUpClass()
def page(doc,case,slot,size):
 pg=doc.new_page(width=841.89,height=595.28);original=fix._put
 for side in (0,1):
  sample='合成甲乙' if side==0 else '合成丙丁'
  def put(obj,x,y,text,fs=7,font='fixture-cjk'):
   if side!=slot or text!=sample or y!=89:return original(obj,x,y,text,fs,font)
   shift=side*418.1
   def draw(x,t,sy=89,fs=size):return original(obj,shift+x,sy,t,fs,'fixture-cjk')
   if case=='right_truncated':draw(405-size*1.3,'架空虹雪')
   elif case=='left_truncated':draw(252-size*1.25,'架空虹雪')
   elif case=='right_single_cross':draw(405-size*.7,'虹')
   elif case=='left_single_cross':draw(252-size*.25,'雪')
   elif case=='right_inside':draw(405-size*3.2,'架空虹')
   elif case=='left_inside':draw(253,'架空雪')
   elif case=='separate_left':draw(266,'架空虹雪');draw(238,'注',fs=6)
   elif case=='separate_right':draw(266,'架空虹雪');draw(409,'注',fs=6)
   elif case=='sameowner_far':draw(262,'架空虹雪'+(' '*45)+'注')
   elif case=='separate_row':draw(266,'架空虹雪');draw(249,'注',sy=72,fs=7)
   elif case=='normal_split':draw(262,'架空');draw(290,'虹雪')
   elif case=='empty':return
   elif case=='normal':draw(275,'架空虹雪')
  with patch.object(fix,'_put',side_effect=put):fix._grid(pg,side*418.1,sample)
worker=r"""
import sys,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from bulk_salary_only import all_page_rows
from withholding_reader import extract,pdf_page_count
from recipient_name import decode
results={}
for file in sorted(Path(sys.argv[2]).glob('*.pdf')):
 count=pdf_page_count(file)
 rows=all_page_rows(file,2026)
 results[file.stem]=dict(rows=rows,decoded=[decode(x.get('RECIPIENT_NAME_HEX','')) for x in rows])
print(json.dumps(results,ensure_ascii=False))
"""
cases=['right_truncated','left_truncated','sameowner_far','right_inside','normal_split','normal']
# Actual selected one-page two-up native reader with fresh PDFs; no product writes.
with tempfile.TemporaryDirectory(dir=ROOT) as td:
 d=Path(td)
 for case in cases:
  for slot in (0,1):
   for size in (11,):
    with fitz.open() as doc:
     page(doc,case,slot,size);doc.save(d/f'{case}-{slot}-{size}.pdf')
 for lane in ('f','m'):
  results={}
  for version in ('base','v3'):
   r=subprocess.run([sys.executable,'-c',worker,str(p/lane/version/'tools'),str(d)],capture_output=True,text=True)
   if r.returncode:raise RuntimeError(r.stderr)
   results[version]=json.loads(r.stdout)
  (ROOT/f'b3-{lane}.json').write_text(json.dumps(results,ensure_ascii=False))
  for k in results['base']:
   a,b=[results[v][k] for v in ('base','v3')]
   # wires: list keys/values, compare all non-name/business status fields
   print(lane,k,a['decoded'],b['decoded'],[(x.get('STATUS'),x.get('REASON')) for x in a['rows']],[(x.get('STATUS'),x.get('REASON')) for x in b['rows']],flush=True)
