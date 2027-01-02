"""Independent D. No original data; reproducible given base/ + YEAR_ORDER.patch."""
from pathlib import Path
import csv, hashlib, itertools, json, os, shutil, subprocess, sys
from tempfile import TemporaryDirectory
HERE=Path(__file__).resolve().parent
CODE='EDIT_SOURCE_YEAR_AFTER_TARGET'
GENERIC='EDIT_SOURCE_TAX_OR_DEDUCTIONS_REVIEW'
def layer(tree):
    sys.path.insert(0, str(tree/'tools'))
    from batch_manual_edit import INPUT_COLUMNS,recalculate_file,evidence_from_edit,evaluated_row,reconstruct_total
    from bulk_salary_only import write_batch_bridge,COLUMNS,REPORT_COLUMNS
    from test_batch_manual_edit import source,data_row
    def wire(rows):
        with TemporaryDirectory() as tmp:
            src,dst=(Path(tmp)/s for s in ('a','b'))
            with src.open('w',newline='',encoding='ascii') as out:
                w=csv.DictWriter(out,INPUT_COLUMNS,delimiter='\t',lineterminator='\n')
                w.writeheader();w.writerows(rows)
            try: count=recalculate_file(src,dst)
            except ValueError as e:
                assert not dst.exists()
                return str(e)
            with dst.open(encoding='ascii',newline='') as rd:
                reader=csv.DictReader(rd,delimiter='\t')
                assert len(reader.fieldnames)==55
                result=list(reader); assert len(result)==count
                return result
    cases=[]
    mutations=[{}, {'EDIT_WARNINGS':'CONFLICT_G26'}, {'EDIT_WARNINGS':'AMBIGUOUS_X|INVALID_M'}, {'EDIT_WARNINGS':'UNSUPPORTED_X'}, {'EDIT_WARNINGS':'YEAR_NOT_APPROVED'}, {'EDIT_WARNINGS':'NOTE_X'}, {'EDIT_TRIAL_DONATION':'3000'}, {'EDIT_MUNI_CLASS':'UNCERTAIN'}, {'EDIT_SOCIAL_INSURANCE':''}, {'EDIT_SALARY_REFERENCE':'10'}, {'EDIT_SALARY_REFERENCE':'-20'}, {'EDIT_WARNINGS':'Bad Warning'}, {'EDIT_FORMAT':'UNKNOWN'}, {'EDIT_TRIAL_DONATION':'2001'}, {'EDIT_WARNINGS':'INVALID_EDITOR_WARNING_OVERFLOW'}, {'EDIT_WARNINGS':'YEAR_NOT_APPROVED_1'}, {'EDIT_WARNINGS':'NOTE_X|CONFLICT_X'}, {'EDIT_WARNINGS':'NOTE_X|'}, {'EDIT_WARNINGS':'A'*65}, {'EDIT_WARNINGS':'A'*64}, {'EDIT_WARNINGS':'A0_'}, {'EDIT_WARNINGS':'A|Z0_'}]
    for sy,ty,h,slot,midx in itertools.product((2025,2026),(2025,2026),(False,True),range(3),range(len(mutations))):
        inputs=[data_row(j,source(mortgage=j==2)) for j in (1,2,3)]
        inputs[slot]={**data_row(slot+1,source(mortgage=h)), 'EDIT_SOURCE_YEAR':sy,'EDIT_TARGET_YEAR':ty,**mutations[midx]}
        result=wire(inputs)
        cases.append([[sy,ty,h,slot,midx],result])
    for k,v in [('EDIT_SOURCE_YEAR','2027'),('EDIT_TARGET_YEAR','002025'),('EDIT_TARGET_YEAR',''),('PAGE',2)]:
        raw={**data_row(1,source()),k:v}
        cases.append([[k,v],wire([raw])])
    raw={k:str(v) for k,v in data_row(1,source()).items()}; raw['EDIT_TARGET_YEAR']='2025'
    r,t=evidence_from_edit(raw); row=evaluated_row(1,raw['RECIPIENT_NAME_HEX'],r,t,reconstruct_total(r,t))
    bridge={}
    for label,changes in [('correct',{}),('status',{'STATUS':'PROVISIONAL'}),('float_year',{'YEAR':2025.0}),('txt_year',{'YEAR':'2025'}),('wrong_year',{'YEAR':2026}),('wrong_src',{'EDIT_SOURCE_YEAR':2025}),('wrong_target',{'EDIT_TARGET_YEAR':2026}),('warn',{'EDIT_WARNINGS':'CONFLICT_G26'}),('fake_limit',{'REFERENCE_LIMIT':1000}),('short',None),('legacy_held_generic',None)]:
        with TemporaryDirectory() as tmp:
            dst=Path(tmp)/'a';dst.write_bytes(b'sentinel')
            pr=({**row,'REASON':CODE,**(changes or {})} if changes is not None else {k:row[k] for k in COLUMNS})
            if label=='short':pr['REASON']=CODE
            if label=='legacy_held_generic': pr['REASON']=GENERIC
            try:write_batch_bridge([pr],dst)
            except ValueError as e:
                assert dst.read_bytes()==b'sentinel'
                bridge[label]=str(e)
            else:
                bridge[label]='accepted:'+dst.read_text().splitlines()[1].split('\t')[1]
    if 'year_order_diagnostic_warnings_clear' in __import__('bulk_salary_only').__dict__:
        from bulk_salary_only import year_order_diagnostic_warnings_clear as wc
        import re
        from decimal import Decimal
        # All nine generated branches below construct direct batches with valid
        # earlier taxpayer and inconsistent last record. Must preserve previous file.
        prior_raw={k:str(v) for k,v in data_row(1,source()).items()}
        pr,pt=evidence_from_edit(prior_raw); first=evaluated_row(1,prior_raw['RECIPIENT_NAME_HEX'],pr,pt,reconstruct_total(pr,pt))
        variants=[]
        for k in ('YEAR','EDIT_SOURCE_YEAR','EDIT_TARGET_YEAR'):
            variants += [{k:v} for v in (float(row[k]), str(row[k]), Decimal(row[k]),True,False,None,"",row[k]+1)]
        prefixes=('INVALID_','CONFLICT_','AMBIGUOUS_','UNSUPPORTED_','YEAR_NOT_APPROVED')
        for v in prefixes:
            for suffix in ('','A','0'):
                for w in (v+suffix, 'NOTE|'+v+suffix, v+suffix+'|NOTE'):
                    assert not wc(w)
                    variants.append({'EDIT_WARNINGS':w})
        for w in (None,[],True,0,'|','A||B','|A','A|','A B','A;B','a0_','Ａ','\t','\n','A'*65,'A'*64+'|'+'B'*64+'|'+'C'*64+'|'+'D'*64):
            assert not wc(w)
            variants.append({'EDIT_WARNINGS':w})
        variants.extend(({'STATUS':'PROVISIONAL'},{'REFERENCE_LIMIT':0},{'FILING_LIMIT':1000}, {'FILING_TRIAL_DONATION':3000,'FILING_TRIAL_BURDEN':2000},{'R_SOURCE_YEAR':2026}))
        late_count=0
        with TemporaryDirectory() as tmp:
            dst=Path(tmp)/'prior.tsv';write_batch_bridge([first],dst);old=dst.read_bytes()
            for changes in variants:
                bad={**row,'PAGE':2,**changes}
                try:write_batch_bridge([first,bad],dst)
                except ValueError:
                    assert dst.read_bytes()==old
                    late_count+=1
                else:raise Exception(f'Accepted late malformed row: {changes!r}')
        bridge['late_invalid_preserved']=late_count
        # independent ASCII warning grammar (not using regex implementation)
        def expectation(s):
            return isinstance(s,str) and len(s)<=250 and (s=='' or all(1<=len(c)<=64 and all(ch in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_' for ch in c) and not c.startswith(prefixes) for c in s.split('|')))
        warning_cases=list(itertools.product('AZ09_|aＡ-',repeat=3))
        tested=[''.join(c) for c in warning_cases]+['','X'*64,'_','X'*64+'|'+'Y'*64,'A'*63+'|'+'B'*63+'|'+'C'*63+'|'+'D'*58,'A'*63+'|'+'B'*63+'|'+'C'*63+'|'+'D'*58+'Z']
        for s in tested:assert wc(s)==expectation(s),s
        bridge['warning_grammar_cases']=len(tested)
        # Check actual wire schema construction static. Legacy record sizes
        # must permit warning index before reason rendering; short headers reject.
        vba=(tree/'vba'/'TaxLawUpdater.bas').read_text()
        def block(name):return vba.split('Private Function '+name+'()',1)[1].split('End Function',1)[0]
        old = re.findall(r'"(EDIT_[A-Z0-9_]+)"',block('BatchEditFieldHeaderLegacy'))
        expanded=old+re.findall(r'"(EDIT_[A-Z0-9_]+)"',block('BatchEditFieldHeader'))
        trial=expanded+re.findall(r'"(EDIT_[A-Z0-9_]+)"',block('BatchEditFieldHeaderTrial'))
        for i,n in ((20,'EDIT_SOURCE_YEAR'),(21,'EDIT_TARGET_YEAR'),(24,'EDIT_WARNINGS')):
            assert all(cols[i-20]==n for cols in (old,expanded,trial))
        assert [len(COLUMNS)+len(REPORT_COLUMNS)+2+len(cols)+(2 if j==2 else 0) for j,cols in enumerate((old,expanded,trial))]==[47,52,55]
        assert vba.count('Option Compare Text')==0
        guard=vba.split('If CStr(pieces(9)) = "'+CODE+'" Then',1)[1].split('        End If',1)[0]
        assert 0<=guard.index('Not withEdit Then')<guard.index('pieces(20)')<guard.index('pieces(24)')
        assert guard.count('Err.Raise')==3
        bridge['VBA_legacy_static_lengths']=[47,52,55]
    return [cases,bridge]
if sys.argv[1:]:
    print(json.dumps(layer(Path(sys.argv[1]))));sys.exit()
with TemporaryDirectory() as tmp:
    fresh=Path(tmp)/'f';shutil.copytree(HERE/'base',fresh,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    patch=HERE/'YEAR_ORDER_V2.patch';sha=hashlib.sha256(patch.read_bytes()).hexdigest()
    subprocess.run(['patch','-s','--fuzz=0','-p1','-i',str(patch)],cwd=fresh,check=True)
    r= [json.loads(subprocess.check_output([sys.executable,'-B',__file__,str(t)])) for t in (HERE/'base',fresh)]
    totals=dict(batches=len(r[0][0]),valid_batches=0,invalid_unchanged=0,rows_checked=0,reasons_improved=0)
    for (ka,a),(kb,b) in zip(r[0][0],r[1][0],strict=True):
        assert ka==kb
        if isinstance(a,str):
            assert a==b
            totals['invalid_unchanged']+=1
            continue
        totals['valid_batches']+=1
        sy,ty,h,slot,midx=ka
        for j,(ar,br) in enumerate(zip(a,b,strict=True)):
            totals['rows_checked']+=1
            assert list(ar)==list(br) and len(br)==55
            if ar!=br:
                assert (sy,ty,j)==(2026,2025,slot)
                assert ar['STATUS']==br['STATUS']=='HOLD' and ar['REASON']==GENERIC and br['REASON']==CODE
                assert all(ar[k]==br[k] for k in ar if k!='REASON')
                assert all(not v for k,v in br.items() if k.startswith('R_') or k.startswith('FILING_') or k=='REFERENCE_LIMIT')
                assert midx not in (1,2,3,4,8,9,14,15,16)
                totals['reasons_improved']+=1
    assert totals['reasons_improved']>0
    cmd=[sys.executable,'-B','-m','unittest','test_edit_year_order_diagnostic','test_batch_manual_edit','test_batch_mortgage_one_stop','test_automatic_slip_reference','test_native_hold_reason_labels']
    suite=subprocess.run(cmd,cwd=fresh/'tools',capture_output=True,text=True)
    assert suite.returncode==0,suite.stderr
    print(json.dumps({'patch_sha256':sha,'independent_matrix':totals,'sink_mutations':r[1][1], 'replayed_unittest':suite.stderr.splitlines()[-4:],'Windows_Excel':'NOT_RUN'},indent=2))
