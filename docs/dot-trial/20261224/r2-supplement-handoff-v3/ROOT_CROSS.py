import csv,json,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from test_g47_family_reference import source
from test_source_salary_high_adjustment import make
from withholding_reader import extract
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS
from copy import deepcopy
out={}
claims={"life_deduction_reference":5000,"old_long_premium_reference":1000,"special_relative_count":1,"special_relative_deduction_reference":10000}
for year in (2025,2026):
 for gross in (8_500_001,9_000_000,10_000_001,20_000_000):
  for family in ('no-adjust','under16_count','dependent_special_count'):
   base=make(year,gross,0) if family=='no-adjust' else source(gross,year,family)
   controls=[('control',{})]+[(key+':zero',{key:0}) for key in claims]+[(key+':positive',{key:v}) for key,v in claims.items()]
   with tempfile.TemporaryDirectory() as td:
    path=Path(td)
    inputs=[]
    for idx,(lab,extra) in enumerate(controls):
     f=path/f'{idx}.json'
     f.write_text(json.dumps({'schema':'furusato-withholding/v1','year':year,'fields':{**base['fields'],**extra}}))
     x=extract(f);inputs.append(x)
    with patch('withholding_reader.pdf_page_count',return_value=len(inputs)),patch('withholding_reader.extract',side_effect=inputs):
     rows=all_page_rows(path/'synthetic.pdf',target_year=year)
    ts=path/'out.tsv';write_batch_bridge(rows,ts)
    with ts.open(encoding='ascii',newline='') as f: read=list(csv.DictReader(f,delimiter='\t'))
    for idx,((lab,extra),x,r) in enumerate(zip(controls,inputs,read)):
     a=make_automatic_reference(x,year)
     k=f'{year}:{gross}:{family}:{lab}'
     out[k]={'auto':a,'row':{c:r[c] for c in ['STATUS','REASON','REFERENCE_LIMIT','FILING_LIMIT',*REPORT_COLUMNS]}}
     assert len(read)==len(inputs),k
     if r['STATUS']=='HOLD': assert all(r[c]=='' for c in ['REFERENCE_LIMIT','FILING_LIMIT',*REPORT_COLUMNS]),k
print(json.dumps(out,sort_keys=True))
