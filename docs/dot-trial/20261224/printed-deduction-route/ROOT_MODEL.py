"""Synthetic fixed reader-finish→actual auto/bridge comparison, no private inputs."""
from audit_salary_donation_limit import BASIC, independent_nta_fifth_table_salary_income
from audit_withholding_reconciliation import progressive_income_tax
from withholding_reader import finish
from automatic_slip_reference import make_automatic_reference
from bulk_salary_only import all_page_rows, REPORT_COLUMNS, write_batch_bridge, evaluate_page
from pathlib import Path
from unittest.mock import patch
from tempfile import TemporaryDirectory
from collections import Counter
import json,csv
out=Counter()
for source,target in [(2025,2025),(2025,2026),(2026,2026)]:
  for gross in [1000000,2000000,4000000,7000000,8800000,10000000]:
    salary=independent_nta_fifth_table_salary_income(source,gross)
    basic=next(v for cap,v in BASIC[source] if salary<=cap)
    for social in [0,300000]:
      total=basic+social; tax=progressive_income_tax(max(0,salary-total)//1000*1000)*1021//100000*100
      fields=dict(salary_gross=gross,salary_reference=salary,basic_reference=basic,social_insurance=social,deductions_reference=total,income_tax_withheld=tax)
      for fmt in ["STRUCTURED_JSON","PDF_TEXT","PDF_PAGE_SELECTED"]:
        base=finish(source,fields,fmt,[])
        normal=make_automatic_reference(base,target)
        assert normal['status']=="AUTO_REFERENCE",(fields,normal)
        for k in ['life_deduction_reference','old_long_premium_reference','special_relative_count','special_relative_deduction_reference']:
          for v in [1,100,10000]:
            record=finish(source,{**fields,k:v},fmt,[])
            assert record['fields'][k]==v
            result=make_automatic_reference(record,target)
            with patch("withholding_reader.pdf_page_count",return_value=3),patch("withholding_reader.extract",side_effect=[base,record,base]):
              rows=all_page_rows(Path("synthetic.pdf"),target)
            out[f"{k}:{result['status']}:{rows[1]['STATUS']}"]+=1
            assert rows[0]['STATUS']==rows[2]['STATUS']=="PROVISIONAL"
            assert rows[0]['REFERENCE_LIMIT']==rows[2]['REFERENCE_LIMIT']==normal['limit']
            if result['status']=="HOLD":
              assert 'limit' not in result
              assert rows[1]['REFERENCE_LIMIT']==rows[1]['FILING_LIMIT']==""
              assert all(rows[1][j]=="" for j in REPORT_COLUMNS)
            # Exact integer zero is no new positive evidence; preserve baseline.
            zero=finish(source,{**fields,k:0},fmt,[])
            assert make_automatic_reference(zero,target)==normal
            out["zero_control"]+=1
            if source==target and k=="old_long_premium_reference":
              out[f"legacy_g45:{evaluate_page(1,record)['STATUS']}"]+=1
            if gross==7000000 and social==300000 and fmt=="STRUCTURED_JSON" and v==1:
              with TemporaryDirectory() as folder:
                path=Path(folder)/"b.tsv"
                write_batch_bridge(rows,path)
                data=list(csv.DictReader(path.open(encoding='ascii'),delimiter='\t'))
                assert data[1]['STATUS']==rows[1]['STATUS']
                if rows[1]['STATUS']=="HOLD": assert data[1]['REFERENCE_LIMIT']==data[1]['FILING_LIMIT']==""
              out["actual_wire_fixture"]+=1
print(json.dumps(out,sort_keys=True))
