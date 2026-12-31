import csv,io,subprocess,sys,tempfile,json
from pathlib import Path
C=Path(__file__).resolve().parent
G=C.parent/'furu-31-1235-formal-a'/'guided'
sys.path.insert(0,str(G/'tools'))
from bulk_salary_only import native_hold_reason,write_batch_bridge,COLUMNS
S='PDF_SPECIAL_RELATIVE_BOX_REVIEW'
base=dict(salary_gross=3200000,salary_reference=2160000,deductions_reference=1350000,income_tax_withheld=41300,social_insurance=310000)
count=0
for src in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','TEXT_LABELS'):
 for field in ('AMBIGUOUS_special_relative_count','AMBIGUOUS_special_relative_deduction_reference'):
  for additional in ([],['UNSUPPORTED_G26_INCLUDED_AMOUNT_REVIEW'],['SYNTHETIC_UNKNOWN_REASON']):
   for missing in [None,*base]:
    data={k:v for k,v in base.items() if k!=missing};n=native_hold_reason(dict(format=src,warnings=[field]+additional,fields=data))
    target=('AUTO_SOURCE_HOLD' if src not in ('PDF_TEXT','PDF_PAGE_SELECTED') else 'PDF_MULTIPLE_SOURCE_REVIEW' if additional or missing else S)
    assert n==target,(src,field,additional,missing,n,target);count+=1
out={}
for status in ('PROVISIONAL','HOLD'):
 for amount in (None,'',34000):
  for when in ('alone','second'):
   with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'out.tsv';p.write_bytes(b'ORIGINAL SENTINEL')
    good=dict.fromkeys(COLUMNS,'');good.update(PAGE=1,STATUS='PROVISIONAL',REFERENCE_LIMIT=34000,REASON='AUTO_SOURCE_ASSUMPTION')
    test=dict.fromkeys(COLUMNS,'');test.update(PAGE=2 if when=='second' else 1,STATUS=status,REFERENCE_LIMIT=amount,REASON=S)
    try:write_batch_bridge([good,test] if when=='second' else [test],p);rejected=False
    except ValueError:rejected=True
    exp=status!='HOLD' or amount==34000
    assert rejected==exp,(status,amount,when)
    if rejected:assert p.read_bytes()==b'ORIGINAL SENTINEL'
    else:assert S in p.read_text()
    out[f'{status}-{amount!r}-{when}']={'rejected':rejected,'preexisting_untouched_if_rejected':rejected}
v=(G/'vba/TaxLawUpdater.bas').read_text();func=v.split('Private Function BatchWireReasonAllowed',1)[1].split('End Function',1)[0];assert func.index('If code = "PDF_SPECIAL_RELATIVE_BOX_REVIEW" And status <> "HOLD" Then Exit Function')<func.index('If Not (code Like')
assert 'If Not BatchWireReasonAllowed(status, CStr(pieces(9))) Then' in v and 'record(11) = BatchReasonLabel(CStr(pieces(9)))' in v
lines=v.split('Case "PDF_SPECIAL_RELATIVE_BOX_REVIEW"',1)[1].split('Case ',1)[0]
assert all(s in lines for s in ('G72','G74','原票','再取込'))
(C/'contracts.json').write_text(json.dumps(dict(reason_cells=count,producer=out,vba_static_guard_and_active_caller=True,excel_run=False),indent=2))
print(count,len(out),'static VBA accepted')
