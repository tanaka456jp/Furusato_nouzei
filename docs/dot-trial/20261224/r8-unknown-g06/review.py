import csv,importlib.util,sys,copy,json,tempfile,hashlib
from pathlib import Path
from collections import Counter
from unittest.mock import patch
root=Path(__file__).resolve().parent.parent/'furu-r8-g06-unexplained-20261224-a'
sys.path.insert(0,str(root/'candidate/tools'))
import automatic_slip_reference as new
from bulk_salary_only import all_page_rows,write_batch_bridge,REPORT_COLUMNS,FILING_TRIAL_COLUMNS
from audit_withholding_reconciliation import reconcile
spec=importlib.util.spec_from_file_location('base_reference',root/'base/tools/automatic_slip_reference.py')
old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
oldsrc=(root/'base/tools/automatic_slip_reference.py').read_text()
newsrc=(root/'candidate/tools/automatic_slip_reference.py').read_text()
delta='''        elif source_year == target_year == 2026 and nonbasic != social:
            # A matched source withholding (G08), even zero, proves only
            # arithmetic against G06. With no reviewed deduction detail,
            # do not copy its unexplained surplus to resident-tax relief.
            # No personal/family category is inferred from a residual.
            return hold("MORTGAGE_DEDUCTION_DETAIL_REVIEW")
'''
assert newsrc.count(delta)==1 and newsrc.replace(delta,'')==oldsrc
assert 'if mortgage_present or family_details_entered or blank_g26_low or adjustment:' in oldsrc
assert 'if nonbasic < social:' in oldsrc
assert 'MORTGAGE_DEDUCTION_DETAIL_REVIEW' in (root/'candidate/vba/TaxLawUpdater.bas').read_text()
assert '"MORTGAGE_DEDUCTION_DETAIL_REVIEW"' in (root/'candidate/tools/bulk_salary_only.py').read_text()

# Independently transcribed source-derived statutory test assumptions (NOT
# official acceptance of current law or any real individual's deduction).
# Use quick-deduction integer formulas, not product progressive_income_tax.
def salary(y,g):
    if y==2025:
        if g<651000:return 0
        if g<1900000:return g-650000
    else:
        if g<741000:return 0
        if g<2191000:return g-740000
        if g<2193000:return 1451000
        if g<2196000:return 1453000
        if g<2200000:return 1456000
    if g<3600000:return 2800*(g//4000)-80000
    if g<6600000:return 3200*(g//4000)-440000
    if g<=8500000:return 9*g//10-1100000
    return g-1950000
def basic(y,s):
    thresholds=(1320000,3360000,4890000,6550000,23500000)
    values=(950000,880000,680000,630000,580000) if y==2025 else (1040000,1040000,1040000,670000,620000)
    return next(v for t,v in zip(thresholds,values) if s<=t)
def national(s,d):
    t=max(0,s-d)//1000*1000
    for ceiling,rate,quick in ((1950000,5,0),(3300000,10,97500),(6950000,20,427500),(9000000,23,636000),(18000000,33,1536000),(40000000,40,2796000),(10**15,45,4796000)):
        if t<=ceiling:return t*rate//100-quick
def source(y,g,social,extra,fmt='PDF_TEXT',**detail):
    s=salary(y,g);b=basic(y,s);d=b+social+extra
    t=national(s,d)-detail.get('mortgage_credit',0)
    return {'year':y,'format':fmt,'warnings':[], 'fields':{'salary_gross':g,'salary_reference':s,'basic_reference':b,'deductions_reference':d,'social_insurance':social,'income_adjustment':0,'income_tax_withheld':t*1021//100000*100,**detail}}
hold={'status':'HOLD','reason':'MORTGAGE_DEDUCTION_DETAIL_REVIEW'}
result=Counter()
for g in (741000,1191000,2191000,2194000,2197000,2200000,3599999,3600000,6599999,6600000,8500000,8500001,10000000,20000000):
    for social in (0,300000):
        for extra in (0,1,270000,350000,380000,800000):
            for fmt in ('PDF_TEXT','PDF_PAGE_SELECTED','STRUCTURED_JSON','STRUCTURED_TEXT','TEXT_LABELS'):
                v=source(2026,g,social,extra,fmt)
                assert reconcile(2026,v['fields'])['source_tax']=='MATCH'
                first=old.make_automatic_reference(copy.deepcopy(v),2026)
                second=new.make_automatic_reference(copy.deepcopy(v),2026)
                if not extra:
                    assert second==first,(g,social,fmt,second,first)
                    result['ordinary_unchanged']+=1
                    if second['status']=='AUTO_REFERENCE':result['ordinary_numeric_unchanged']+=1
                else:
                    assert second==hold,(g,social,extra,fmt,second)
                    result['unexplained_hold']+=1
                    result['withholding_zero_hold' if v['fields']['income_tax_withheld']==0 else 'withholding_positive_hold']+=1
                    if first.get('status')=='AUTO_REFERENCE':result['old_numeric_now_held']+=1
for g in (651000,2000000,2194000,3600000,6600000,8500000,20000000):
    for target in (2025,2026):
        for social in (0,300000):
            for extra in (0,1,270000,350000):
                for fmt in ('PDF_TEXT','STRUCTURED_JSON'):
                    v=source(2025,g,social,extra,fmt);assert reconcile(2025,v['fields'])['source_tax']=='MATCH'
                    before=old.make_automatic_reference(v,target);after=new.make_automatic_reference(v,target)
                    assert after==before,(g,target,extra,before,after)
                    result['prior_year_unchanged']+=1
                    if after['status']=='AUTO_REFERENCE':result['prior_year_number_unchanged']+=1
# Residual <social must retain existing inconsistency; wrong withholding retains
# existing source tax guard and basic mismatch retains source-basis guard.
for g in (2000000,7000000):
    v=source(2026,g,300000,-1)
    assert new.make_automatic_reference(v,2026)==old.make_automatic_reference(v,2026)=={'status':'HOLD','reason':'SOURCE_DEDUCTIONS_INCONSISTENT'}
    v=source(2026,g,300000,270000);v['fields']['income_tax_withheld']+=100
    assert new.make_automatic_reference(v,2026)==old.make_automatic_reference(v,2026)=={'status':'HOLD','reason':'SOURCE_TAX_NOT_RECONCILED'}
    v=source(2026,g,300000,270000);v['fields']['basic_reference']-=1
    assert new.make_automatic_reference(v,2026)==old.make_automatic_reference(v,2026)=={'status':'HOLD','reason':'MORTGAGE_BASIC_DEDUCTION_REVIEW'}
    result['earlier_error_order_unchanged']+=3
# Documented, independent detailed branches retained: no inferred widow/parent.
details=[
 ('life',40000,dict(life_new=120000,life_deduction_reference=40000,under23_life_eligible_flag=0),28000),
 ('spouse',380000,dict(spouse_deduction_reference=380000,spouse_income_reference=300000,spouse_eligibility_flag=1),330000),
 ('general dependent',380000,dict(dependent_general_count=1),330000),
 ('special dependent',630000,dict(dependent_special_count=1),450000),
 ('earthquake',20001,dict(earthquake_deduction_reference=20001),10001),
 ('under16 enhanced life',60000,dict(under16_count=1,under23_life_eligible_flag=1,life_new=120000,life_deduction_reference=60000),28000),
 ('mortgage',0,dict(mortgage_possible_credit=300000,mortgage_credit=278500,mortgage_claim_count=1,mortgage_occupancy_year=2024),0),
]
examples=[]
for label,extra,detail,resident_relief in details:
    v=source(2026,7000000,1000000,extra,'STRUCTURED_JSON',**detail)
    v['municipality_hint']={'class':'STANDARD'}
    assert reconcile(2026,v['fields'])['source_tax']=='MATCH',(label,v)
    before=old.make_automatic_reference(v,2026);after=new.make_automatic_reference(v,2026)
    assert before==after,(label,before,after)
    assert after['status']=='AUTO_REFERENCE',(label,after)
    assert after['report_trace']['R_RESIDENT_DEDUCTIONS']==1430000+resident_relief,(label,after)
    examples.append(v);result['detailed_verified_number_unchanged']+=1
    if 'mortgage' not in label:
        bad=source(2026,7000000,1000000,extra+1,'STRUCTURED_JSON',**detail)
        assert old.make_automatic_reference(bad,2026)==new.make_automatic_reference(bad,2026)==hold
        result['detailed_residual_hold_unchanged']+=1
# Old transport-only fixture was valid for the old fallback, not evidence of
# actual filing superiority. Exact old G08 reconstructed without mutation.
old_v={'year':2026,'format':'PDF_TEXT','warnings':[],'fields':{'salary_gross':8800000,'salary_reference':6850000,'deductions_reference':2871190,'social_insurance':2183340,'income_tax_withheld':375800,'basic_reference':620000}}
assert old_v['fields']['income_tax_withheld']==national(6850000,2871190)*1021//100000*100
assert old.make_automatic_reference(old_v,2026)['status']=='AUTO_REFERENCE'
assert new.make_automatic_reference(old_v,2026)==hold
result['old_transport_fixture_explicit_negative']+=1
# Actual batch bridge; mock only extraction from a fictional path, not calculation.
batch=[source(2026,741000,0,0),source(2026,7000000,1000000,270000),examples[1],source(2025,7000000,1000000,270000),source(2026,1500000,50000,350000),examples[-1],source(2026,7000000,1000000,380001,'STRUCTURED_JSON',dependent_general_count=1),source(2026,7000000,1000000,0)]
with patch('withholding_reader.pdf_page_count',return_value=len(batch)),patch('withholding_reader.extract',side_effect=batch):
    rows=all_page_rows(Path('SYNTHETIC_NO_FILE.pdf'),target_year=2026)
expected=['PROVISIONAL','HOLD','PROVISIONAL','PROVISIONAL','HOLD','PROVISIONAL','HOLD','PROVISIONAL']
assert [r['STATUS'] for r in rows]==expected,[(r['STATUS'],r['REASON']) for r in rows]
with tempfile.TemporaryDirectory() as d:
    p=Path(d)/'batch.tsv';write_batch_bridge(rows,p)
    with p.open(encoding='ascii',newline='') as f:tsv=list(csv.DictReader(f,delimiter='\t'))
for i,(row,t,expect) in enumerate(zip(rows,tsv,expected),1):
    assert int(t['PAGE'])==i and t['STATUS']==expect
    if expect=='HOLD':
        assert row['REASON']==t['REASON']=='MORTGAGE_DEDUCTION_DETAIL_REVIEW'
        assert all(row[k]==t[k]=='' for k in ['REFERENCE_LIMIT','FILING_LIMIT',*REPORT_COLUMNS,*FILING_TRIAL_COLUMNS])
    else:
        assert t['REFERENCE_LIMIT']==str(new.make_automatic_reference(batch[i-1],2026)['limit'])
result['actual_mixed_tsv_rows']=len(batch)
result['actual_mixed_tsv_holds']=expected.count('HOLD')
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
data={'base_product':blob(root/'base/tools/automatic_slip_reference.py'),'product':blob(root/'candidate/tools/automatic_slip_reference.py'),'test':blob(root/'candidate/tools/test_automatic_slip_reference.py'),'counts':dict(result),'scope':'LIMITED_SOURCE_DERIVED_SYNTHETIC_ONLY','actual_slips':'NOT_RUN','tax_acceptance':'NOT_RUN','windows_excel':'NOT_RUN'}
Path('D_RESULT.json').write_text(json.dumps(data,indent=2)+'\n')
print(json.dumps(data,indent=2))
