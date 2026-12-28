import re,sys,ast,io,csv,unittest,collections,subprocess
from pathlib import Path
P=Path("furu-28-1430-D/v4.bas")
assert subprocess.check_output(["git","hash-object",str(P)],text=True).strip()=="85f6472713f2443e5a724c61410bb48053876d23"
s=P.read_text()
sys.path.insert(0,'furu-28-1428-json-b/tools')
sys.path.insert(0,str(P.parent.resolve()))
import withholding_reader as R,automatic_slip_reference as A,bulk_salary_only as B, test_automatic_slip_reference as fixture
def body(name):
 return s.split('Private Function '+name+'(',1)[1].split('End Function',1)[0]
def literals(text):return set(re.findall(r'"([A-Za-z0-9_]+)"',text))
def cases(name):
 return set.union(*(literals(line) for line in body(name).splitlines() if line.lstrip().startswith('Case "')))
prefix=literals(body('SingleKnownWarning'))
tokens=cases('SingleFixedWarning')|{p+k for p in prefix for k in cases('SingleWarningField')}
assert tokens==B._SOURCE_WARNING_CODES
fatals=literals(body('SingleFatalWarning'))
assert fatals==set(A.FATAL_WARNINGS)
caveats=cases('SingleAutoCaveat')
# The normal cases below exercise ordinary, estimate-only, prior-year and separately held rows.
count=collections.Counter(); lens=collections.Counter();distinct=set()
def gate(w,a):
 if w:
  parts=w.split(';')
  if len(w)>32000 or not all(re.fullmatch('[A-Za-z0-9_]{1,64}',v) and v.upper() in tokens for v in parts): return False
 else:parts=[]
 if a is None:return True
 ac=a.split(';');aset=set(ac)
 return (bool(a) and len(a)<=230 and len(aset)==len(ac) and aset<=caveats and
         {'SALARY_ONLY_ASSUMED','LOCAL_TAX_RESIDENCE_UNCONFIRMED','NATIONAL_TO_LOCAL_DEDUCTIONS_ASSUMED','NO_OTHER_CREDITS_ASSUMED'}<=aset and
         not (aset & {'FIRST_YEAR_TAX_RETURN_REQUIRED','MORTGAGE_FILING_ONLY_PROVISIONAL'}) and 'NO_TAX_RETURN_ONE_STOP_ASSUMED' in aset and len(aset & {'MUNICIPALITY_FROM_DOCUMENT_ASSUMED','MUNICIPALITY_RATE_UNCERTAIN'})==1 and
         ('BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO' in aset)==('BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW' in {v.upper() for v in parts}) and
         not any(v.upper().startswith(tuple(fatals)) for v in parts))
standard=A.make_automatic_reference(fixture.source(),2025)['reason']
for tok in tokens:
 for case in (tok,tok.lower(),tok.swapcase()):
  assert gate(case,None)
  if case.upper().startswith(tuple(fatals)):
   assert not gate(case,standard);count['known_fatal_x3']+=1
  count['known_source_x3']+=1
for bad in ('BAD','PRIVATE_TOKEN_123','ABC=1','ＡＭＢＩＧＵＯＵＳ_SALARY_GROSS','SALARY_ONLY_ASSUMED','INVALID_','INVALID_PII','"CONFLICT_life_old"','X'*65,';','UNVERIFIED_SOURCE_ONLY;'):
 assert not gate(bad,None);count['unknown_rejected']+=1
def track(ex,target,*args,**kw):
 out=A.make_automatic_reference(ex,target,*args,**kw)
 if not isinstance(ex,dict):return out
 w=ex.get('warnings')
 if not isinstance(w,list) or any(not isinstance(t,str) for t in w) or B.source_warning_codes(w) is None:return out
 if out['status']=='AUTO_REFERENCE' and type(out.get('limit')) is not int:return out
 report={**ex,'status':ex.get('status','READY_FOR_EXCEL_CROSSCHECK'),'automatic_reference':out}
 try:
  buf=io.StringIO();R._write_bridge_rows(report,csv.writer(buf,delimiter='\t'))
 except (TypeError,KeyError,ValueError):return out
 rows=dict(csv.reader(io.StringIO(buf.getvalue()),delimiter='\t'));aw=rows.get('AUTO_WARNINGS')
 got=gate(rows['WARNINGS'],aw);count['producer_'+out['status']]+=1
 assert got == (aw is None or len(aw)<=230),(rows,got)
 if aw:
  lens['accepted' if got else 'existing_over230']+=1;distinct.add(aw)
 return out
fixture.make_automatic_reference=track
names=[n for n in unittest.defaultTestLoader.getTestCaseNames(fixture.AutoReferenceTests) if not any(x in n for x in ('batch','per_page','cli','v2_','v3_','v4_','real_json','editor_metadata'))]
suite=unittest.TestSuite(fixture.AutoReferenceTests(n) for n in names);result=unittest.TestResult();suite.run(result);assert result.wasSuccessful(),(result.errors,result.failures)
bl='BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW';aw='BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO';see=standard+';'+aw
for x in (bl,bl.lower(),'INCOMPLETE_OR_UNVERIFIED;'+bl.lower(),bl+';MULTIPAGE_SELECTED_PAGE_REVIEW'):
 assert gate(x,see) and not gate(x,standard);count['blank_declared_required_pair']+=2
for x in ('','MULTIPAGE_SELECTED_PAGE_REVIEW','INCOMPLETE_OR_UNVERIFIED'):
 assert not gate(x,see) and gate(x,standard);count['blank_declared_required_pair']+=2
# Source textual wiring and pre-mutating order: model is not Excel execution.
core=s.split('Public Sub ImportWithholding()',1)[1].split('End Sub',1)[0];assert core.index('CheckedSingleWarnings')<core.index('ValidSingleAutoCaveats')<core.index('If fatalSourceWarning Then')<core.index('ThisWorkbook.SaveCopyAs')<core.index('extra.Range("B45").Value2 = checkedLimit')
assert 'sourceCodes & ";", ";BLANK_SOCIAL_INSURANCE_REQUIRES_REVIEW;", vbTextCompare)' in body('ValidSingleAutoCaveats')
assert 'If seen.Exists("BLANK_SOCIAL_INSURANCE_ASSUMED_ZERO") <>' in body('ValidSingleAutoCaveats')
assert 'ValidSingleAutoCaveats(CStr(fields("AUTO_WARNINGS")), CStr(fields("WARNINGS")))' in core
print('sourceCodes',len(tokens),'fatal',sum(t.startswith(tuple(fatals)) for t in tokens),'caveats',len(caveats),'real producer condition-methods',len(names),'grouped',dict(count),'lengths',dict(lens),'distinct actual caveat strings',len(distinct))

assert 'If seen.Exists("FIRST_YEAR_TAX_RETURN_REQUIRED") Or seen.Exists("MORTGAGE_FILING_ONLY_PROVISIONAL") Then Exit Function' in body('ValidSingleAutoCaveats')
assert 'If Not seen.Exists("NO_TAX_RETURN_ONE_STOP_ASSUMED") Then Exit Function' in body('ValidSingleAutoCaveats')
for marker in ('FIRST_YEAR_TAX_RETURN_REQUIRED','MORTGAGE_FILING_ONLY_PROVISIONAL','FIRST_YEAR_TAX_RETURN_REQUIRED;MORTGAGE_FILING_ONLY_PROVISIONAL'):
 for value in (standard+';'+marker,standard.replace('NO_TAX_RETURN_ONE_STOP_ASSUMED',marker)):
  assert not gate('',value)
assert gate('',standard)
codes=[]
for k in ('G27','G30','G31','G32','G33','G34'):
 warnings=list(R._native_life_amount_veto([(20,30,40,45,k+'X')],[],{}));assert len(warnings)==1,(k,warnings)
 field,warn=warnings[0]; assert warn=='UNSUPPORTED_'+k+'_UNPARSED_AMOUNT'
 assert B.source_warning_codes([warn])==[warn]
 report=R.finish(2025,fixture.source()['fields'],'PDF_TEXT',[warn]); report['automatic_reference']=A.make_automatic_reference(report,2025); mem=io.StringIO();R._write_bridge_rows(report,csv.writer(mem,delimiter='\t')); br=dict(csv.reader(io.StringIO(mem.getvalue()),delimiter='\t'))
 assert br['AUTO_STATUS']=='HOLD' and 'AUTO_LIMIT' not in br and gate(br['WARNINGS'],br.get('AUTO_WARNINGS')) and not gate(br['WARNINGS'],standard),(k,br)
 codes.append(warn)
print('Filing-only numeric refused 6, normal 1. Actual damaged native labels into held bridge',len(codes))
