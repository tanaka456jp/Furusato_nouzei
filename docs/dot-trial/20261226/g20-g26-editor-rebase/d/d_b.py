from pathlib import Path
import sys,json,tempfile
D=Path(__file__).resolve().parent; P=D.parent
which=sys.argv[1]
sys.path.insert(0,str(P/'b'/'work'/'tools'))
if which=='baseline':sys.path.insert(0,str(P/'root'/'cold'/'tools'))
from test_native_g26_included import NativeG26Included
from bulk_salary_only import all_page_rows
fixture=NativeG26Included();fixture.setUpClass()
f=fixture.base
data=[
('split_long',[('31',125,200),('0000',158,200)],None),
('split_run2',[('3100',123,200),('00',169,200)],None),
('split_lit',[('31 0000',130,200)],None),
('three_parts',[('3',123,200),('10',138,200),('000',166,200)],None),
('space_nbsp',[('31\xa00000',132,200)],None),
('grouped',[('310,000',140,200)],310000),
('integer',[('310000',134,200)],310000),
('tight_components',[('31',134,200),('0000',144.01,200)],310000),
('badcomma',[('31,0000',132,200)],None),
('sign',[('+310000',133,200)],None),
('vertical_frag',[('31',130,197),('0000',141,202)],None)]
res=[]
for name,parts,want in data:
 for side in (0,1):
  with f.fitz.open() as doc:
   pg=doc.new_page(width=841.89,height=595.28)
   for i,off in enumerate((0,418.1)):fixture._grid(pg,shift=off,lower='310000' if i!=side else None,spread=True)
   for s,x,y in parts:f._put(pg,x+418.1*side,y,s,9,'helv')
   with f._contents(doc) as fp:r=all_page_rows(fp,target_year=2026)
  row=r[side];other=r[1-side]
  assert (other['STATUS'],other['SOCIAL_INSURANCE'])==('PROVISIONAL',310000)
  info=[name,side,row['STATUS'],row['SOCIAL_INSURANCE'],row['EDIT_SOCIAL_INSURANCE'],row['REFERENCE_LIMIT']]
  res.append(info)
  if which=='new':
   assert (row['STATUS'],row['SOCIAL_INSURANCE'])==(('HOLD','') if want is None else ('PROVISIONAL',want)),info
   if want is None:assert row['EDIT_SOCIAL_INSURANCE']==row['REFERENCE_LIMIT']=='',info
(D/f'D_B_{which}.json').write_text(json.dumps(res,indent=1)); print(which,len(res),[r[:2] for r in res if r[2]!='HOLD'])
