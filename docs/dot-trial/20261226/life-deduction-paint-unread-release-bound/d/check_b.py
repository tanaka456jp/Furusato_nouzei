from test_native_personal_relief import NativePersonalReliefMarks as F
from unittest.mock import patch
from bulk_salary_only import all_page_rows
from withholding_reader import extract
F.setUpClass(); f=F()
def pair(lmode,rmode):
 with f.fitz.open() as doc:
  p=doc.new_page(width=841.89,height=595.28)
  for i,(shift,(bm,am)) in enumerate(zip((0.,418.1),(lmode,rmode))):
   put=f._put
   def putdraw(pg,x,y,v,s,font):
    if y==328 and x in (shift+299,shift+372):
     mode=(bm if x==shift+299 else am)
     pg.insert_text((x,y),v,fontsize=s,fontname=font,render_mode=mode);return
    return put(pg,x,y,v,s,font)
   with patch.object(f,'_put',side_effect=putdraw):
    f._grid(p,shift,'架空甲' if not i else '架空乙');f._put(p,shift+372,328,'0',9,'helv')
  with f._contents(doc) as path:
   return all_page_rows(path,2026),[extract(path,page_number=i+1) for i in range(2)]
normal,normal_r=pair((0,0),(0,0));count=0
for l,r in [((7,3),(0,0)),((0,0),(3,7)),((3,0),(0,7)),((0,3),(7,0)),((1,2),(2,1)),((0,0),(0,0))]:
 rows,reports=pair(l,r)
 for i,ms in enumerate([l,r]):
  expected={'INVALID_MULTIFORM_'+k for k,m in zip(('basic_reference','income_adjustment'),ms) if m in (3,7)}
  assert {w for w in reports[i]['warnings'] if w.startswith('INVALID_MULTIFORM_')}==expected,(i,ms,reports[i])
  if expected: assert (rows[i]['STATUS'],rows[i]['REFERENCE_LIMIT'])==('HOLD','')
  else: assert rows[i]==normal[i]
  count+=1
print('B',count)
