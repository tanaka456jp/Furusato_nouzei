import json,collections,hashlib
from pathlib import Path
here=Path(__file__).parent
base=here.parent/'furu-01-1335-warning-b'
expected={
'formal':['2a2d1256a4cbe8fa628a6e96c40cab6aa4bacd85','b5bb55f23340fd707cf6401a2a2f50c06b630015','9b72fc0d7b41fb67e25d92bc25ca35c9a9f24d2f','c875182d91c46639c1061717e768e53b1ab977f7','e00a1dce0c58a0938b52f7443d06b07c2a8b805e'],
'formal-v2':['427f193306d2dec5c47a565711637f831bbe20d8','1b03d4defab1fe349b5ff08fbf06a0b9da1cd4ff','2a396151866a5e1f6a59ac80c913e3b1b589eb23','c875182d91c46639c1061717e768e53b1ab977f7','e00a1dce0c58a0938b52f7443d06b07c2a8b805e'],
'pr9':['d526ecc7c8aa4ce7c6cac2afe7378593f266df8f','970d7bdd3078655c95c1d24711d6f71e5905059e','4ee57e137e594721483abe30c12cfa40eabb46f6','86cb56b5c075ec1037cca6da56e75876fb0ef782','3426a990c8c845e59f609232e49d967dc27a20b3'],
'pr9-v2':['5ce5e237cbe287deb91ae7d91aa1894bd4d7ccf8','f0cd100f29e7ff073fa4500b70ac7ab1c79972a5','4ee57e137e594721483abe30c12cfa40eabb46f6','86cb56b5c075ec1037cca6da56e75876fb0ef782','3426a990c8c845e59f609232e49d967dc27a20b3']}
def blob(p):
    b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
for k,v in expected.items():
    assert [blob(base/k/'tools'/n) for n in ['bulk_salary_only.py','automatic_slip_reference.py','batch_manual_edit.py','withholding_reader.py','two_up_withholding.py']]==v
summary={}
for b in ['formal','pr9']:
    old=json.loads((here/(b+'.json')).read_text());new=json.loads((here/(b+'-v2.json')).read_text())
    stat=collections.Counter();changes=collections.Counter()
    assert len(old['direct'])==len(new['direct']) and len(old['physical'])==len(new['physical'])
    for a,c in zip(old['direct'],new['direct']):
        assert (a['case'],a['seed'],a['fmt'])==(c['case'],c['seed'],c['fmt'])
        assert a['edit_nonwarning']==c['edit_nonwarning']
        stat['all_nonwarning_fields_same']+=1
        x,y=a['auto'],c['auto'];stat['auto_cases']+=1
        if x['status']=='AUTO_REFERENCE' and y['status']!='AUTO_REFERENCE':
            stat['old_auto_to_hold']+=1;changes[a['case']]+=1
        elif x['status']!='AUTO_REFERENCE' and y['status']=='AUTO_REFERENCE':raise AssertionError('new unsafe admission')
        elif x['status']==y['status']=='AUTO_REFERENCE':
            stat['both_auto']+=1;assert x==y
        else: stat['both_hold']+=1
        if a['direct']!=c['direct']:
            stat['direct_diff']+=1
            assert a['case'] in ('malformed_nested','malformed_type')
            assert c['direct']['STATUS']=='HOLD' and c['direct']['REFERENCE_LIMIT']==''
        if a['wire']!=c['wire']:stat['wire_canonical_diff']+=1
        if a['case']=='AMBIGUOUS_SPECIAL_RELATIVE_SUBORDINATE_COUNT':assert c['wire']==a['case']
    for a,c in zip(old['physical'],new['physical']):
        assert a['case']==c['case']
        for stage in ['first','again']:
            x,y=a[stage],c[stage];stat['physical_rounds']+=1
            if x['STATUS']=='PROVISIONAL' and y['STATUS']=='HOLD':stat['old_provisional_to_hold']+=1
            elif x['STATUS']=='HOLD' and y['STATUS']=='PROVISIONAL':raise AssertionError('new manual admission')
            elif x['STATUS']==y['STATUS']=='PROVISIONAL':
                stat['both_prov']+=1
                assert {k:v for k,v in x.items() if k!='EDIT_WARNINGS'}=={k:v for k,v in y.items() if k!='EDIT_WARNINGS'}
            else:stat['both_wire_hold']+=1
            if y['STATUS']=='HOLD':assert not any(y[k] for k in ['REFERENCE_LIMIT','FILING_LIMIT','FILING_TRIAL_DONATION','FILING_TRIAL_BURDEN'])
    summary[b]={'counts':dict(stat),'auto_suppressed_cases':dict(changes),'g06_source':new['g06_source'],
                'raw_outputs':{k:blob(here/(k+'.json')) for k in (b,b+'-v2')}}
print(json.dumps(summary,indent=2,ensure_ascii=False))
