from test_native_life_box_integrity import NativeLifeBoxIntegrity as F,FIELDS
F.setUpClass()
f=F()
from withholding_reader import extract
from bulk_salary_only import all_page_rows
for tag,field in FIELDS.items():
 for kind,pieces in [('dec',[(103,'80.50')]),('sep',[(103,'+'),(133,'50')]),('unit',[(103,'500'),(145,'円')]),('blank',[]),('long-typo',[(103,'99')]),('invalid-short',[(103,'99')])]:
  anchor=tag+{'long-typo':'AB','invalid-short':'A'}.get(kind,'')
  r,row=f.read(anchor,pieces)
  print(tag,kind,r['fields'].get(field),row['STATUS'],any(tag+'_UNPARSED_AMOUNT' in w for w in r['warnings']),flush=True)
