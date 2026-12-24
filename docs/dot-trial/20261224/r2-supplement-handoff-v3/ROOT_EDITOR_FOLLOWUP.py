"""Synthetic source vs unedited scenario. Not formal acceptance, not real Excel."""
import csv,json,tempfile
from pathlib import Path
from test_source_salary_high_adjustment import make
from withholding_reader import finish
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import pack_editor_source
from batch_manual_edit import INPUT_COLUMNS,recalculate_file
cases = {}
for label, extra in [('control',{}),('printed_g27_unmatched',{'life_deduction_reference':5000})]:
 e=make(2026,9_000_000,0)
 e=finish(2026,{**e['fields'],**extra},'STRUCTURED_JSON')
 a=make_automatic_reference(e,2026)
 packed=pack_editor_source(e,2026)
 with tempfile.TemporaryDirectory() as td:
  i=Path(td)/'input.tsv';o=Path(td)/'out.tsv'
  with i.open('w',encoding='ascii',newline='') as f:
   w=csv.DictWriter(f,fieldnames=INPUT_COLUMNS,delimiter='\t',lineterminator='\n');w.writeheader();w.writerow(dict(PAGE=1,RECIPIENT_NAME_HEX='',**packed))
  recalculate_file(i,o)
  with o.open(encoding='ascii',newline='') as f:r=list(csv.DictReader(f,delimiter='\t'))[0]
  cases[label]={'initial_status':a['status'],'initial_reason':a['reason'],'source_warnings':e['warnings'],'editor_original_g27_available':'EDIT_LIFE_DEDUCTION_REFERENCE' in packed,'unchanged_editor_recalc':{k:r[k] for k in ('STATUS','REASON','REFERENCE_LIMIT','FILING_LIMIT','SOURCE_TAX','TOTAL_DEDUCTIONS')}}
print(json.dumps(cases,indent=2))
