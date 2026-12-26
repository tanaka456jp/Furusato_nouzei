from itertools import product
from collections import Counter
from tempfile import TemporaryDirectory
from pathlib import Path
import json
from batch_manual_edit import evaluated_row
from bulk_salary_only import native_hold_reason,write_batch_bridge
gs=("UNSUPPORTED_G08_UNPARSED_AMOUNT","INVALID_MULTIFORM_income_tax_withheld","UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW")
other=("UNSUPPORTED_G20_UNPARSED_COUNT","UNSUPPORTED_NATIVE_UNASSIGNED_COUNT","UNRECOGNIZED_REASON",None)
formats=('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','SCAN_OCR')
c=Counter()
for src,extra,fmt in product(gs,other,formats):
 wr=[src]+([extra] if extra else [])
 act=native_hold_reason({'format':fmt,'warnings':wr})
 exp=('AUTO_SOURCE_HOLD' if fmt not in formats[:2] else 'PDF_MULTIPLE_SOURCE_REVIEW' if extra else 'PDF_SOURCE_TAX_REVIEW')
 assert exp==act, (wr,fmt,exp,act);c['source_reason']+=1
 for missing2, guard in product((None,'salary_gross','salary_reference','social_insurance'),(None,{'invalid':True})):
  fields={'salary_gross':1440000,'salary_reference':700000,'social_insurance':0}
  if missing2:fields.pop(missing2)
  rec={'format':fmt, 'fields':fields, 'year':2026,'warnings':[x.upper() for x in wr], 'source_guard_tags':[],'source_deduction_guard':guard}
  row=evaluated_row(1,'',rec,2026,None,reason='EDIT_REQUIRED_FIELDS_MISSING')
  expected=act if not missing2 and guard is None and fmt in formats[:2] else 'EDIT_REQUIRED_FIELDS_MISSING'
  assert row['REASON']==expected and row['STATUS']=='HOLD' and all(row[k]=='' for k in ('FILING_LIMIT','REFERENCE_LIMIT','SOURCE_TAX')),(fmt,wr,missing2,guard,expected,row['REASON'])
  c['editor_gate_matrix']+=1
with TemporaryDirectory() as tmp:
 p=Path(tmp)/'out'
 for st,cap in product(('HOLD','PROVISIONAL'),('',0,1000)):
  p.write_bytes(b'prior')
  try:write_batch_bridge([{'PAGE':1,'STATUS':st,'REFERENCE_LIMIT':cap,'REASON':'PDF_SOURCE_TAX_REVIEW'}],p);ok=True
  except ValueError:ok=False
  assert ok==(st=='HOLD' and cap=='')
  assert ok or p.read_bytes()==b'prior'
  c['writer_integrity']+=1
print(json.dumps(c,sort_keys=True))
