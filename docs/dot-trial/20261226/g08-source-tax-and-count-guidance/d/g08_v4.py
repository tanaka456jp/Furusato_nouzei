from itertools import product
from collections import Counter
from bulk_salary_only import native_hold_reason, all_page_rows
from unittest.mock import patch
from pathlib import Path
from batch_manual_edit import evaluated_row
import json
gs=("UNSUPPORTED_G08_UNPARSED_AMOUNT","INVALID_MULTIFORM_income_tax_withheld")
comp="UNSUPPORTED_MULTIFORM_SOURCE_TAX_REVIEW"
warnings=(*gs,comp,"UNSUPPORTED_G20_UNPARSED_COUNT","UNRECOGNIZED_WARNING")
formats=('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','SCAN_OCR')
counts=Counter()
base={'format':'PDF_TEXT','schema':'furusato-withholding-extract/v1','year':2026,'status':'REQUIRES_REVIEW','fields':{'salary_gross':3200000,'salary_reference':2160000,'deductions_reference':1350000,'income_tax_withheld':41300,'social_insurance':310000,'basic_reference':1040000},'municipality_hint':{'class':'STANDARD'}}
for n in (1,2,3):
 for seq,fmt in product(product(warnings,repeat=n),formats):
  known=set(seq)&set((*gs,warnings[3]))
  unknown=set(seq)-set((*gs,warnings[3]))
  new=bool(known&set(gs))
  count=warnings[3] in known
  expected=('AUTO_SOURCE_HOLD' if fmt not in formats[:2] or not known
       else 'PDF_SOURCE_TAX_REVIEW' if new and not count and unknown<={comp}
       else 'PDF_G20_COUNT_REVIEW' if count and not new and not unknown
       else 'PDF_MULTIPLE_SOURCE_REVIEW')
  assert expected==native_hold_reason({'format':fmt,'warnings':list(seq)})
  if fmt in formats[:2]:
   if set(seq)=={comp}:
    with patch("withholding_reader.pdf_page_count", return_value=1), patch("withholding_reader.extract",return_value={**base,"format":fmt,"warnings":list(seq)}):r=all_page_rows(Path("synthetic.pdf"), target_year=2026)[0]
    assert r['STATUS']=='HOLD' and r['REASON']=='SOURCE_TAX_NOT_RECONCILED' and r['REFERENCE_LIMIT']=='',(fmt,seq,r['REASON'])
    counts['old_source_reconciliation_priority']+=1
  fields={'salary_gross':1440000,'salary_reference':700000,'social_insurance':0}
  for missing,guard in product((None,'salary_gross','salary_reference','social_insurance'),(None,{'invalid':True})):
   f={k:v for k,v in fields.items() if k!=missing}
   record={'format':fmt,'year':2026,'fields':f,'warnings':[x.upper() for x in seq],'source_guard_tags':[],'source_deduction_guard':guard}
   row=evaluated_row(1,'',record,2026,None,reason='EDIT_REQUIRED_FIELDS_MISSING')
   target=expected if new and not missing and guard is None and fmt in formats[:2] else 'EDIT_REQUIRED_FIELDS_MISSING'
   assert row['REASON']==target and row['STATUS']=='HOLD' and all(row[k]=='' for k in ('FILING_LIMIT','REFERENCE_LIMIT','SOURCE_TAX')),(fmt,seq,missing,guard,target,row['REASON'])
   counts['editor_precedence']+=1
  counts['source_classification']+=1
print(json.dumps(counts,sort_keys=True))
