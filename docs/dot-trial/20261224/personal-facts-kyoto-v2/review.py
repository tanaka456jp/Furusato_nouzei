"""Independent D, static/factual tax reference; no real recipients."""
import argparse,collections,copy,hashlib,itertools,json,sys
from pathlib import Path
from oracle import *
p=argparse.ArgumentParser();p.add_argument('candidate',type=Path);p.add_argument('out',type=Path);a=p.parse_args()
sys.path.insert(0,str(a.candidate.resolve()/'tools'))
from research_r8_personal_facts import assess_category,relief_from_reviewed_facts
counts=collections.Counter();failed=[];mismatch=collections.Counter();admission=collections.Counter()
def check(group,desc,ok,observed=None):
 counts[group]+=1
 if not ok:
  mismatch[group]+=1
  if len(failed)<50:failed.append(dict(group=group,case=desc,observed=observed))
def no_authority(x):return isinstance(x,dict) and x.get('authority')=='NONE' and x.get('tax_calculation')==x.get('donation_limit')=='NOT_EVALUATED'
def fixture(scope,**kw):return dict(copy.deepcopy(BASE_FACTS),assessment_date=SCOPES[scope],**kw) if 'assessment_date' not in kw else dict(copy.deepcopy(BASE_FACTS),**kw)
C=dict(BASE_CHILD)
def child(**kw):return dict(C,**kw)
# 18 distinct child rosters: valid/no child, exact child income edge, each failed/unknown dimension,
# existential valid-vs-ineligible mixed list, and uncertain aggregate. Distinct units matter.
rosters=[[],[C],[child(aggregate_after_loss=579999)],[child(aggregate_after_loss=580001)],
 [child(aggregate_after_loss=620000)],[child(aggregate_after_loss=620001)],[child(aggregate_after_loss=None)],
 [child(is_child=False)],[child(is_child=None)],[child(same_livelihood=False)],[child(same_livelihood=None)],
 [child(claimed_elsewhere=True)],[child(claimed_elsewhere=None)],
 [child(is_child=None,aggregate_after_loss=620001)],
 [child(same_livelihood=None,claimed_elsewhere=True)],
 [child(is_child=None),child(aggregate_after_loss=620001)],
 [child(is_child=None),C],[child(claimed_elsewhere=True),child(is_child=False)]]
incomes=(0,1_349_999,1_350_000,1_350_001,4_999_999,5_000_000,5_000_001,None)
for scope,inc,m,w,de,dep,complete_roster,children in itertools.product(
  SCOPES,incomes,(MAR,OTHER,DIV,WID,None),(True,False,None),(True,False,None),
  (True,False,None),(True,False),rosters):
 f=fixture(scope,aggregate_income=inc,marital_status=m,female=w,
           deemed_marriage=de,has_confirmed_dependent=dep,children_complete=complete_roster,children=children)
 possibilities=outcomes(f);expected_category=expected(f)
 r=assess_category(scope=scope,facts=f)
 ok=(r.get('category')==expected_category and r.get('status')==('REFERENCE_CLASSIFIED' if expected_category is not None else 'HOLD_FACTS_INCOMPLETE') and set(r.get('possible_categories',[]))==possibilities and no_authority(r))
 check('all_completions',[scope,inc,m,w,de,dep,complete_roster,children],ok,r)
 admission[str(expected_category)]+=1
for scope in SCOPES:
 for inc in (0,5_000_000,5_000_001,None):
  r=assess_category(scope=scope,facts=fixture(scope,marital_status=MISS,aggregate_income=inc))
  check('missing_spouse_exception',[scope,inc],r.get('status')=='HOLD_EXCEPTIONAL_MARITAL_STATUS' and r.get('category') is None and no_authority(r),r)
 # Even obviously none must reject malformed unrelated input rather than treating it zero
 for key in BASE_FACTS:
  f=fixture(scope,marital_status=MAR);del f[key]
  r=assess_category(scope=scope,facts=f)
  check('missing_field',[scope,key],r.get('status','').startswith('HOLD') and r.get('category') is None and no_authority(r),r)
 for key,values in {
    'assessment_date':['2026-11-30','2027-01-02','2026-12-30','2026-12-31T00:00:00',20261231,None,True],
    'ordinary_resident':[False,None,1,'true'],'facts_reviewed':[False,None,1,'true'],
    'subject_key':[None,True,'','a'*31,'a'*33,'A'*32,'z'*32,'a'*31+'\n',{},[]],
    'reviewed_parent_role':['parent','father ','Father',1,False,[],{}],
    'aggregate_income':[-1,False,True,0.0,'1350000',{},[]],
    'female':[1,0,'yes',[],{}],'deemed_marriage':[0,1,'false',[],{}],
    'has_confirmed_dependent':[0,1,'0',[]],'children_complete':[0,1,None,'true',[]],
    'marital_status':['divorced','dead','UNKNOWN',False,{},[]],
    'children':[None,(),{},[None],[{}],[{**C,'age':7}], [C]*101]
 }.items():
  for v in values:
   f=fixture(scope,marital_status=MAR);f[key]=v
   r=assess_category(scope=scope,facts=f)
   check('malformed_field',[scope,key,str(v)[:50]],r.get('status','').startswith('HOLD') and r.get('category') is None and no_authority(r),r)
 for key in C:
  missing=dict(C);missing.pop(key)
  r=assess_category(scope=scope,facts=fixture(scope,marital_status=MAR,children=[missing]))
  check('malformed_child',[scope,key,'missing'],r.get('status','').startswith('HOLD') and r.get('category') is None,r)
  vals=[-1,True,False,620000.0,'0',{},[]] if key=='aggregate_after_loss' else [1,0,'true',{},[]]
  for v in vals:
   r=assess_category(scope=scope,facts=fixture(scope,marital_status=MAR,children=[C,child(**{key:v})]))
   check('malformed_child',[scope,key,str(v)],r.get('status','').startswith('HOLD') and r.get('category') is None and no_authority(r),r)
 f=fixture(scope,extra_mark='WIDOW')
 r=assess_category(scope=scope,facts=f)
 check('not_a_source_mark',[scope],r.get('status','').startswith('HOLD') and r.get('category') is None and no_authority(r),r)
for s in ('foo',2026,None,False,[],{}):
 r=assess_category(scope=s,facts=fixture('national_deduction'))
 check('unsupported_scope',str(s),r.get('status','').startswith('HOLD') and r.get('category') is None and no_authority(r),r)
def local_difference(r,role):
 return 0 if r=='none' else 10000 if r=='widow' or (r=='single_parent' and role=='father') else 50000 if r=='single_parent' and role=='mother' else None
def get_amounts(nf,rf,ef):
 n=expected(nf);r=expected(rf);e=expected(ef);inc=rf['aggregate_income']
 return (AMOUNTS[n][0] if n is not None else None, AMOUNTS[r][1] if r is not None else None,
         None if e is None else (e!='none' and inc<=1350000),local_difference(r,rf['reviewed_parent_role']))
def bundle(n,r,e):return relief_from_reviewed_facts(national=n,resident=r,exemption=e)
def bundle_status(x):
 # True when decision is only factual, not approval of resident levy or donation limit.
 return no_authority(x) and all(no_authority(p) for p in x.get('parts',{}).values())
# Distinct aggregate_income basis can change national/local eligibility without
# changing physical same-date facts. Jan1 status independently supplied.
for ni,ri,m,sex,de,dependent,children,j_next,role in itertools.product(
 (0,1350000,5000000,5000001),(0,1349999,1350000,1350001,4999999,5000000,5000001),
 (MAR,OTHER,DIV,WID),(True,False,None),(False,None,True),(True,False,None),
 ([],[C],[child(aggregate_after_loss=None)]),(MAR,OTHER,WID,None),('father','mother',None)):
 nf=fixture('national_deduction',aggregate_income=ni,marital_status=m,female=sex,deemed_marriage=de,has_confirmed_dependent=dependent,children=children,reviewed_parent_role=role)
 rf=fixture('resident_deduction',aggregate_income=ri,marital_status=m,female=sex,deemed_marriage=de,has_confirmed_dependent=dependent,children=children,reviewed_parent_role=role)
 ef=fixture('resident_exemption',aggregate_income=ri,marital_status=j_next,female=sex,deemed_marriage=de,has_confirmed_dependent=dependent,children=children,reviewed_parent_role=role)
 expect=get_amounts(nf,rf,ef);x=bundle(nf,rf,ef);ax=x.get('amounts',{})
 ok=((ax.get('national_deduction'),ax.get('resident_deduction'),ax.get('special_resident_exemption'),ax.get('resident_personal_difference'))==expect
    and x.get('status')==('HOLD_FACTS_INCOMPLETE' if any(expected(i) is None for i in (nf,rf,ef)) or expect[-1] is None else 'REFERENCE_CLASSIFIED')
    and ax.get('ordinary_levy_and_donation_limit')=='NOT_EVALUATED' and bundle_status(x))
 check('snapshot_combination',[ni,ri,m,sex,de,dependent,children,j_next,role],ok,x)
# Distinct resident income bases (same prior-year total) and unresolved actual
# amounts may never be copied or repaired from national or adjacent snapshot.
for ni,ri,ei in itertools.product((0,1349999,1350000,1350001,None),repeat=3):
 if ni is not None and ri is not None and ri==ei:continue
 x=bundle(fixture('national_deduction',aggregate_income=ni),
          fixture('resident_deduction',aggregate_income=ri),
          fixture('resident_exemption',aggregate_income=ei))
 check('income_basis_disagreement',[ni,ri,ei],x.get('status')=='HOLD_INCOME_BASIS' and 'amounts' not in x and bundle_status(x),x)
# Contradictory concrete same-date physical facts in the same person's
# national/resident records are not independently possible. Different
# income tax bases above are separate from this invariant.
for key,va,vb in [('marital_status',MAR,WID),('marital_status',DIV,WID),('female',True,False),('deemed_marriage',True,False),('reviewed_parent_role','father','mother')]:
 for first,second in [(va,vb),(vb,va)]:
  nf=fixture('national_deduction',children=[],marital_status=WID);rf=fixture('resident_deduction',children=[],marital_status=WID)
  nf[key]=first;rf[key]=second
  ef=fixture('resident_exemption',children=[],marital_status=WID)
  x=bundle(nf,rf,ef)
  check('same_date_fact_conflict',[key,first,second],x.get('status')=='HOLD_SAME_DATE_FACT_CONFLICT' and 'amounts' not in x and bundle_status(x),x)
# independently issued pseudonymous person keys should not leak through result
for key_n,key_r,key_e in itertools.product(('a'*32,'b'*32),repeat=3):
 if key_n==key_r==key_e:continue
 x=bundle(fixture('national_deduction',subject_key=key_n),fixture('resident_deduction',subject_key=key_r),fixture('resident_exemption',subject_key=key_e))
 check('subject_mismatch',[key_n[0],key_r[0],key_e[0]],x.get('status')=='HOLD_SUBJECT_MISMATCH' and 'amounts' not in x and bundle_status(x) and key_n not in json.dumps(x) and key_r not in json.dumps(x) and key_e not in json.dumps(x),x)
# Unknown resident role must not inherit national or Jan1 role. Explicit resident
# role controls adjustment difference only, independently of sex flag and other amounts.
for role_n,role_r,role_e,w in itertools.product((None,'father','mother'),(None,'father','mother'),(None,'father','mother'),(True,False,None)):
 if role_n is not None and role_r is not None and role_n!=role_r:continue
 ns=fixture('national_deduction',reviewed_parent_role=role_n,female=w);rs=fixture('resident_deduction',reviewed_parent_role=role_r,female=w);es=fixture('resident_exemption',reviewed_parent_role=role_e,female=w)
 x=bundle(ns,rs,es);ax=x.get('amounts',{});diff=local_difference('single_parent',role_r)
 check('role_no_inference',[role_n,role_r,role_e,w],ax.get('resident_personal_difference')==diff and ax.get('national_deduction')==350000 and ax.get('resident_deduction')==300000 and x.get('status')==('REFERENCE_CLASSIFIED' if diff is not None else 'HOLD_FACTS_INCOMPLETE') and bundle_status(x),x)
# Wrong input date, unreviewed and exceptional scopes globally hold.
for scope in SCOPES:
 for change in ({'assessment_date':'2026-11-30'},{'facts_reviewed':False},{'marital_status':MISS}):
  nf,rf,ef=[fixture(s) for s in SCOPES];idx=list(SCOPES).index(scope);(nf,rf,ef)[idx].update(change)
  x=bundle(nf,rf,ef)
  check('bad_snapshot_blocks_bundle',[scope,change],x.get('status')=='HOLD_INPUT_OR_SCOPE' and 'amounts' not in x and bundle_status(x),x)
def pin(f):
 b=f.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
res=dict(observed='HOLD' if mismatch else 'LIMITED_REVIEWED',cases=sum(counts.values()),groups=counts,mismatches=mismatch,failed_examples=failed,expected_category_counts=admission,official=SOURCES,pins={f.name:pin(f) for f in (a.candidate/'tools').glob('research_r8_personal*.py')},scope='Ordinary R8 national/R9 resident factual classification and special exemption only; incomplete/invalid evidence cannot authorize. No PDF, actual documents, taxes/levy/donation ceiling, WPF/Windows/Excel, customer data or external execution.')
a.out.write_text(json.dumps(res,indent=2,ensure_ascii=False)+'\n')
print(json.dumps({k:res[k] for k in ('observed','cases','mismatches','pins')},ensure_ascii=False))
