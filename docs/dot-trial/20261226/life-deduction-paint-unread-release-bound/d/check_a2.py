from test_native_life_box_integrity import NativeLifeBoxIntegrity as F,FIELDS
from bulk_salary_only import all_page_rows
from withholding_reader import extract
F.setUpClass();f=F().f
def render(tags):
 with f.fitz.open() as doc:
  for tag,entries in tags:
   p=doc.new_page(width=595,height=842);f._single(p)
   if tag:
    f._put(p,50,210,tag,10,'helv')
    for x,v in entries:f._put(p,x,210,v,10,'helv' if v.isascii() else 'japan')
  with f._contents(doc) as path:
   return all_page_rows(path,2026),[extract(path,page_number=i+1) for i in range(len(tags))]
baseline,br=render([('',[])]*3); n=q=0
for tag,field in FIELDS.items():
 for kind,anchor,pieces,exp,expected_field in [
 ('dec',tag,[(103,'80.50')],1,None),('sep',tag,[(103,'+'),(133,'50')],1,None),('amt',tag,[(103,'500'),(145,'円')],0,500),
 ('blank',tag,[],0,None),('letter2',tag+'AB',[(103,'99')],1,None),('letter1',tag+'A',[(103,'99')],1,None),
 ('plain',tag,[(103,'0')],0,0),('comma',tag,[(103,'1,204')],0,1204)]:
  rows,rs=render([('',[]),(anchor,pieces),('',[])])
  assert bool('UNSUPPORTED_'+tag+'_UNPARSED_AMOUNT' in rs[1]['warnings'])==bool(exp),(tag,kind,rs[1])
  assert rs[1]['fields'].get(field)==expected_field
  if exp:assert (rows[1]['STATUS'],rows[1]['REFERENCE_LIMIT'])==('HOLD','')
  if kind=='blank':assert rows[1]==baseline[1]
  assert rows[0]==baseline[0] and rows[2]==baseline[2]
  n+=1;q+=2
print('A2 fields',n,'sibling controls',q)
