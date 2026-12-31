from pathlib import Path
from itertools import product
import sys,importlib.util,json,collections
P=Path(__file__).resolve().parent
def load(p,n):
 s=importlib.util.spec_from_file_location(n,p/'tools/batch_source_deductions.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
sys.path.insert(0,str(P/'formal-new/tools'))
from audit_salary_donation_limit import BASIC
old=load(P/'formal-old','prior');new=load(P/'formal-new','current')
MISS=object()
g=[MISS,0,1,2,-1,7,None,True,False,1.0,'1','0','']
am=[MISS,0,380000,379999,False]
inc=[MISS,0,580000,580001,620000,620001,False]
keys=['spouse_eligibility_flag','spouse_deduction_reference','spouse_income_reference']
def evaluate(mod,f,sy,ty,b,s):
 try:return ['OK',mod.reconcile_mortgage_deductions(f,sy,ty,b,s,s)]
 except mod.MortgageDeductionError as e:return ['HOLD',str(e)]
counts=collections.Counter()
for sy,ty,s,fg,amt,ic,extra in product((2025,2026),(2025,2026),(1440000,8999999,9000001),g,am,inc,(0,379999,380000)):
 b=next(x for hi,x in BASIC[sy] if s<=hi)
 f={'social_insurance':120001,'deductions_reference':120001+b+extra,**dict((k,v) for k,v in zip(keys,(fg,amt,ic)) if v is not MISS)}
 a=evaluate(old,f,sy,ty,b,s);z=evaluate(new,f,sy,ty,b,s)
 trigger=((fg is not MISS and (type(fg) is not int or fg not in (0,1))) or (fg==1 and (amt is MISS) and (ic is MISS)))
 if trigger:assert z==['HOLD','MORTGAGE_SPOUSE_DEDUCTION_REVIEW'],(f,z)
 else:assert z==a,(f,z,a)
 assert z[0]!='OK' or a[0]=='OK'
 counts['total']+=1;counts[a[0]+'→'+z[0]]+=1;counts['scoped-trigger' if trigger else 'outside-equal']+=1
 if a==z:counts['exactly-equal']+=1
print(counts);(P/'E_TYPED_MATRIX.json').write_text(json.dumps(counts,indent=2))
