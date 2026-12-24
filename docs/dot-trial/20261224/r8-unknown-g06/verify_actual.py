from pathlib import Path
from itertools import product
from collections import Counter
import hashlib,json,sys,types
root=Path(__file__).parent
sys.path.insert(0,str(root/'candidate/tools'))
import automatic_slip_reference as new
from audit_salary_donation_limit import BASIC,independent_nta_fifth_table_salary_income
from audit_withholding_reconciliation import progressive_income_tax,reconcile
old=types.ModuleType("fixed_automatic_slip_reference")
file=root/'base/tools/automatic_slip_reference.py'
exec(compile(file.read_bytes(),str(file),"exec"),old.__dict__)
stats=Counter()
for (year,target),gross,social_period,extra,fmt in product([(2025,2025),(2025,2026),(2026,2026)],
 [0,1_000_000,1_350_000,2_000_000,4_000_000,7_000_000,8_500_000,8_800_000,20_000_000],
 [0,1,3], [0,1,100_000,107_850,270_000,350_000,380_000],["PDF_TEXT","STRUCTURED_JSON"]):
 s=independent_nta_fifth_table_salary_income(year,gross)
 basic=next(v for ceiling,v in BASIC[year] if s<=ceiling)
 social=min(gross,social_period*100000)
 total=basic+social+extra
 taxable=max(0,s-total)//1000*1000
 tax=progressive_income_tax(taxable)*1021//100000*100
 f=dict(salary_gross=gross,salary_reference=s,basic_reference=basic,social_insurance=social,
        deductions_reference=total,income_tax_withheld=tax,income_adjustment=0)
 assert reconcile(year,f)["source_tax"]=="MATCH"
 x=dict(year=year,fields=f,format=fmt,warnings=[])
 before=old.make_automatic_reference(x,target)
 after=new.make_automatic_reference(x,target)
 if year==target==2026 and extra:
  assert after=={"status":"HOLD","reason":"MORTGAGE_DEDUCTION_DETAIL_REVIEW"}
  assert before["status"]=="AUTO_REFERENCE",before
  stats["same_year_unexplained_reference_removed"]+=1
  stats["zero_tax_removed" if tax==0 else "positive_tax_removed"]+=1
 else:
  assert before==after
  stats["unmodified_exact_results"]+=1
  stats["same_year_r8_explained_unchanged" if year==target==2026 else "existing_2025_or_prior_carry_unchanged"]+=1
 stats["total"]+=1
def blob(p):
 b=p.read_bytes();return hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()
out=dict(parent="3f884e92372df9cf05644c568bbc39a4ba1f6888",
 patch_sha256=hashlib.sha256((root/"R8_UNKNOWN_G06.patch").read_bytes()).hexdigest(),
 candidates={name:blob(root/"candidate/tools"/name) for name in ("automatic_slip_reference.py","test_automatic_slip_reference.py")},
 fixed_blobs={name:blob(root/"base/tools"/name) for name in ("automatic_slip_reference.py","test_automatic_slip_reference.py")},
 before_after_actual_synthetic=stats,
 full_candidate_unittest="139/139 PASS; see FULL_FINAL.log",
 source_review_only_vba=True,no_real_data=True,windows_excel="NOT_RUN",
 reason="Same-year R8 no-detail fallback only; no numerical limit if G06-G46 != G26. G08 match is not deduction-type proof. Existing explicit category branches and R7 projection unchanged. No personal status inferred, typed review research remains separate and not wired.")
(root/"AUTHOR_EVIDENCE.json").write_text(json.dumps(out,ensure_ascii=False,indent=2)+"\n")
print(json.dumps(out,ensure_ascii=False))
