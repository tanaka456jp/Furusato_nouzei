"""Independent display-reason review; genuine synthetic PDFs using existing fixture layout."""
import argparse,collections,csv,hashlib,importlib.util,itertools,json,re,sys,tempfile
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('product',type=Path);p.add_argument('result',type=Path);a=p.parse_args()
root=a.product.resolve();sys.path.insert(0,str(root/'tools'))
import bulk_salary_only as new
spec=importlib.util.spec_from_file_location('base_bulk',root/'base/tools/bulk_salary_only.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
from withholding_reader import extract,pdf_page_count
from test_native_personal_relief import NativePersonalReliefMarks
fix=NativePersonalReliefMarks('test_mark_candidates_are_distinct_but_never_tax_qualification')
fix.setUpClass()
counts=collections.Counter();fails=[];examples=[];changed=[]
def check(g,tag,v):
 counts[g]+=1
 if not v:fails.append((g,tag))
def pin(p):
 b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
mapping={
 'UNSUPPORTED_WIDOW_MARK_REVIEW':'PDF_WIDOW_MARK_REVIEW',
 'UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW':'PDF_SINGLE_PARENT_MARK_REVIEW',
 'UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT':'PDF_RELIEF_MARK_REVIEW',
 'UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS':'PDF_RELIEF_MARK_REVIEW',
 'UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW':'PDF_RELIEF_MARK_REVIEW',
}
special={ 'PDF_WIDOW_MARK_REVIEW':'PDF_WIDOW_AND_DEDUCTIONS_REVIEW','PDF_SINGLE_PARENT_MARK_REVIEW':'PDF_SINGLE_PARENT_AND_DEDUCTIONS_REVIEW'}
ded='UNSUPPORTED_MULTIFORM_DEDUCTION_REVIEW';generic=['MULTIPAGE_SELECTED_PAGE_REVIEW','INCOMPLETE_OR_UNVERIFIED']
personal=['UNSUPPORTED_WIDOW_MARK_REVIEW','UNSUPPORTED_SINGLE_PARENT_MARK_REVIEW','UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_LAYOUT','UNSUPPORTED_AMBIGUOUS_PERSONAL_RELIEF_MARKS','UNSUPPORTED_PERSONAL_RELIEF_GRAPHIC_REVIEW']
external=['UNSUPPORTED_PERSONAL_RELIEF_TEXT_UNAVAILABLE','UNSUPPORTED_G46_UNPARSED_AMOUNT','UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW','UNSUPPORTED_NATIVE_FORM_OWNERSHIP_UNVERIFIED','CONFLICT_income_tax_withheld','UNKNOWN_PRIVATE_WARNING','BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW']
def expected(fmt,w):
 if fmt not in ('PDF_TEXT','PDF_PAGE_SELECTED') or type(w) is not list or any(type(x) is not str for x in w):return 'AUTO_SOURCE_HOLD'
 marks={mapping[x] for x in w if x in mapping}
 if not marks:return old.native_hold_reason(dict(format=fmt,warnings=w))
 unresolved=set(w)-set(mapping)-set(generic)
 if len(marks)!=1:return 'PDF_MULTIPLE_SOURCE_REVIEW'
 code=next(iter(marks))
 if not unresolved:return code
 if unresolved=={ded} and code in special:return special[code]
 return 'PDF_MULTIPLE_SOURCE_REVIEW'
# All subsets of recognized personal candidates plus at most 2 other warning
# categories, including unknown strings. Duplicate/order/structural flags varied.
for fmt in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','IMAGE_OCR'):
 for n in range(6):
  for marks in itertools.combinations(personal,n):
   for k in (0,1,2):
    for extras in itertools.combinations([ded,*external],k):
     for structure in ([],[generic[0]],[generic[1]],generic):
      ws=[*marks,*extras,*structure]
      for v in (ws,list(reversed(ws))+ws[:1]):
       ex=expected(fmt,v);obs=new.native_hold_reason(dict(format=fmt,warnings=v))
       check('warn_combinations',[fmt,v,obs,ex],obs==ex)
for v in (None,7,'UNSUPPORTED_WIDOW_MARK_REVIEW',{},[None],[True],['UNSUPPORTED_WIDOW_MARK_REVIEW',1]):
 check('bad_warning_type',repr(v),new.native_hold_reason(dict(format='PDF_TEXT',warnings=v))=='AUTO_SOURCE_HOLD')
def examine(path,label,expected_status=None):
 with tempfile.TemporaryDirectory() as td:
  td=Path(td);p0=td/'old.tsv';p1=td/'new.tsv'
  old0=old.all_page_rows(path,target_year=2026);new1=new.all_page_rows(path,target_year=2026)
  old.write_batch_bridge(old0,p0);new.write_batch_bridge(new1,p1)
  def rows(p):
   with p.open() as h:return list(csv.DictReader(h,delimiter='\t'))
  for idx,(b,c) in enumerate(zip(rows(p0),rows(p1)),1):
   ev=extract(path,page_number=idx);w=ev['warnings'];exp=expected(ev['format'],w)
   check('bridge_same_except_reason',[label,idx],{k:v for k,v in b.items() if k!='REASON'}=={k:v for k,v in c.items() if k!='REASON'})
   if c['STATUS']=='HOLD':
    check('held_no_numbers',[label,idx],all(not c[k] for k in ['REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN',*new.REPORT_COLUMNS]))
    if b['REASON'] != c['REASON']:
     changed.append(dict(label=label,logical_slot=idx,old=b['REASON'],new=c['REASON'],warnings=w))
     check('changed_reason_accurate',[label,idx],exp==c['REASON'])
    if any(x in w for x in personal):
     check('known_reason_actual',[label,idx,b['REASON'],c['REASON'],exp],exp==c['REASON'])
   else:
    check('normal_preserved',[label,idx],b==c and c['STATUS']=='PROVISIONAL')
   examples.append((label,idx,c['STATUS'],c['REASON'],w))
  check('all_slots',[label],len(old0)==len(new1)==pdf_page_count(path))
  if expected_status is not None:check('actual_status',[label,[r['STATUS'] for r in new1]],expected_status==[r['STATUS'] for r in new1])
def write(doc,p):
 doc.save(str(p));return p
with tempfile.TemporaryDirectory() as td:
 d=Path(td)
 tests=[((),(),'blank'),(((0,'○'),),(),'widow'),(((1,'○'),),(),'single-parent'),(((0,'○'),(1,'○')),(),'both'),(((2,'○'),),(),'third-cell'),(((3,'○'),),(),'outside'),(((0,'vector'),),(),'vector'),(((1,'image'),),(),'image'),(((1,'annotation'),),(),'annotation'),(((0,'?'),),(),'unknown mark'),(((0,'○'),),('生',),'partial-anchor'),(((0,'wide_check'),),(),'wide-check'),(((1,'horizontal_rule'),),(),'blank-rule')]
 for marks,omit,label in tests:
  with fix.fitz.open() as doc:
   page=doc.new_page(width=595.28,height=841.89);fix._single(page);fix._footer(page,marks=marks,omit=omit,y=610)
   examine(write(doc,d/'solo.pdf'),label,['PROVISIONAL'] if label in ('blank','outside','blank-rule') else ['HOLD']);(d/'solo.pdf').unlink()
 # Deliberately fail G06 detailed reconstruction only in first slot and
 # assert exact reason without disrupting another synthetic person's row.
 for cell in (0,1):
  for target in ('left','right'):
   with fix.fitz.open() as doc:
    pg=doc.new_page(width=841.89,height=595.28)
    # Increase deductions and recompute G08 (R8 taxable 540k; 5%, 102.1%, floor100).
    orig=fix._put
    def changed_put(page,x,y,s,*args,**kw):
     if 100<x-(0 if target=='left' else 418.1)<410 and (s=='1350000' or s=='41300'):
      s={'1350000':'1620000','41300':'27500'}[s]
     return orig(page,x,y,s,*args,**kw)
    fix._put=changed_put
    try:fix._grid(pg,0,'合成甲');fix._grid(pg,418.1,'合成乙')
    finally:fix._put=orig
    fix._footer(pg,marks=((cell,'○'),) if target=='left' else ());fix._footer(pg,418.1,marks=((cell,'○'),) if target=='right' else ())
    pg2=doc.new_page(width=595.28,height=841.89);fix._single(pg2);fix._footer(pg2,y=610,marks=())
    examine(write(doc,d/'mixed.pdf'),f'combined-{target}-{cell}',['HOLD','PROVISIONAL','PROVISIONAL'] if target=='left' else ['PROVISIONAL','HOLD','PROVISIONAL']);(d/'mixed.pdf').unlink()
 with fix.fitz.open() as doc:
  page=doc.new_page(width=595.28,height=841.89);fix._single(page);fix._footer(page,marks=((0,'○'),),y=610);fix._put(page,50,230,'源泉徴収税額: 41301',11);fix._put(page,145,150,'oops',9,'helv')
  examine(write(doc,d/'conflict.pdf'),'conflicts',['HOLD'])
labels=set(mapping.values())|set(special.values())
bas=root/'vba/TaxLawUpdater.bas';basebas=root/'base/vba/TaxLawUpdater.bas'
v=bas.read_text(encoding='utf-8-sig');b=basebas.read_text(encoding='utf-8-sig')
for k in labels:
 pattern=rf'(?m)^        Case "{k}"\n            BatchReasonLabel = "([^"]+)"\n'
 m=re.findall(pattern,v)
 check('static_VBA_literal',k,len(m)==1 and (('候補' in m[0] and '確認' in m[0]) if k!='PDF_RELIEF_MARK_REVIEW' else '不明' in m[0] and '確認' in m[0]))
 v=re.sub(pattern,'',v)
check('VBA_remaining_identity','all lines unchanged',v==b)
res=dict(observed='HOLD' if fails else 'LIMITED_REVIEWED',cases=sum(counts.values()),groups=counts,fail=fails,examples=examples,changed=changed,product={f.name:pin(f) for f in (root/'tools/bulk_salary_only.py',bas)},base={f.name:pin(f) for f in (root/'base/tools/bulk_salary_only.py',basebas)},scope='Observation-only wording. Existing HOLD unchanged; no assertion of eligibility or source arithmetic. Real native PDF synthetic fixtures, actual TSV writer and warning contract; not actual taxpayers/Windows/Excel execution.')
a.result.write_text(json.dumps(res,ensure_ascii=False,indent=2)+'\n'); print(json.dumps({k:res[k] for k in ('observed','cases','fail','changed')},ensure_ascii=False))
