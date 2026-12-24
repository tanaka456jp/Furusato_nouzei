"""Compare exact original and candidate entry with synthetic R7/R8 data only."""
import sys, importlib.util, json
from pathlib import Path
from collections import Counter
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/"candidate/tools"))
from audit_salary_donation_limit import BASIC, independent_nta_fifth_table_salary_income
from audit_withholding_reconciliation import progressive_income_tax
import automatic_slip_reference as new
spec=importlib.util.spec_from_file_location('old',root/'base/tools/automatic_slip_reference.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
c=Counter()
for year,target in ((2025,2025),(2025,2026),(2026,2026)):
 for gross in (1250000,2000000,2090000,2180000,4000000,7000000,8500000,8800000):
  income=independent_nta_fifth_table_salary_income(year,gross)
  basic=next(v for upper,v in BASIC[year] if income<=upper)
  for social in (0,100000,300000):
   for extra in (0,1,100000,270000,350000,380000):
    for fmt in ('PDF_TEXT','STRUCTURED_JSON','STRUCTURED_TEXT'):
     tot=basic+social+extra
     w=progressive_income_tax(max(0,income-tot)//1000*1000)*1021//100000*100
     s=dict(year=year,fields=dict(salary_gross=gross,salary_reference=income,deductions_reference=tot,social_insurance=social,basic_reference=basic,income_tax_withheld=w,income_adjustment=0),format=fmt,warnings=[])
     a=old.make_automatic_reference(s,target);b=new.make_automatic_reference(s,target)
     if year==target==2026 and extra and a.get('status')=='AUTO_REFERENCE':
      assert b=={'status':'HOLD','reason':'MORTGAGE_DEDUCTION_DETAIL_REVIEW'}
      c['prior_auto_now_hold']+=1
      if w==0:c['source_zero']+=1
      else:c['source_positive']+=1
     elif a!=b:
      assert year==target==2026 and extra and a['status']==b['status']=='HOLD'
      c['prior_hold_reason_only']+=1
     else:c['unchanged']+=1
     c['total']+=1
print(json.dumps(dict(c),indent=2))
