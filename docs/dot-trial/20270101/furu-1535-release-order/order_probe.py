"""Actual local JSON file observations, calling exact Python readiness function.
All run/job data is synthetic; neither GitHub CLI nor network is used.
"""
import copy, hashlib, importlib.util, json, random, tempfile
from pathlib import Path

ROOT=Path(__file__).parent
PINS={
'dedicated':('2d10ed2617283ad3f66911ef90a5b1ea9c5ba407','0cf12d8e38bc06f996e8edc473fd567837be3bfc','7c78fb49501e9324ef183c193af1c1e3f91cf8b6','2f3aa4995562a2f7bd4e755630a70dcd7ef3e873'),
'formal':('a1a495a607fafcfece65066b18bd301ac1862d12','1cfc9553f1ca053233f83efb5b2bc6aadad919f8','5c7b5fd19e5cbef5643c726a025051b1d8cfe916','05e3e17388617a9f7a6a6be169d32df5dbb9ef11'),
'actual':('6e27ddf87c0aee8953ce9e59c4d7ee3d5678e332','742b644b8804bd96fd4162fd3b689cc544229796','ffa6428c57b72f1e04a1c35d3f66cdf8026061ea','6746bc8841ef21aa4142e01896c9aeab7a9459f3')
}
def blob(path):
    b=path.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
def load(tag,part):
    path=ROOT/part/tag/'tools/release_readiness.py'
    spec=importlib.util.spec_from_file_location(tag+part,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def result(m,run,jobs,head,rid):
    try:return m.validate_github(run,jobs,head,rid)
    except ValueError as ex:return str(ex)
def synthetic(m,head):
    rid=9001
    run={'id':rid,'head_sha':head,'head_branch':m.BRANCH,'event':'workflow_dispatch',
         'path':'.github/workflows/workbook.yml','status':'completed','conclusion':'success',
         'repository':{'full_name':m.REPOSITORY},'head_repository':{'full_name':m.REPOSITORY},
         'actor':{'type':'User','login':'tanaka456jp'},'triggering_actor':{'type':'User','login':'tanaka456jp'},
         'pull_requests':[{'number':m.RELEASE_PR,'head':{'ref':m.BRANCH,'sha':head,'repo':{'name':'Furusato_nouzei'}}}],
         'run_attempt':1}
    jobs=[{'name':n,'id':rid+i+1,'run_id':rid,'head_sha':head,'run_attempt':1,'status':'completed','conclusion':'success'} for i,n in enumerate(m.RELEASE_JOBS)]
    e=next(j for j in jobs if j['name']=='excel')
    e.update(runner_name=m.PC1,labels=['Windows','furusato-excel','self-hosted'],
             steps=[{'name':n,'number':10*i+5,'status':'completed','conclusion':'success'} for i,n in enumerate(m.EXCEL_RELEASE_STEPS)])
    return run,jobs,rid
def excel(jobs):return next(x for x in jobs if x['name']=='excel')
def main():
    stats={}
    for tag,(oldpin,newpin,wfpin,head) in PINS.items():
        assert blob(ROOT/'base'/tag/'tools/release_readiness.py')==oldpin
        assert blob(ROOT/'candidate'/tag/'tools/release_readiness.py')==newpin
        wf=ROOT/'base'/tag/'.github/workflows/workbook.yml'
        assert blob(wf)==wfpin
        old=load(tag,'base');new=load(tag,'candidate')
        assert old.EXCEL_RELEASE_STEPS==new.EXCEL_RELEASE_STEPS
        # Exact required labels appear in the actual fixed Excel job order.
        lines=wf.read_text().splitlines();start=lines.index('  excel:')
        stop=next(i for i,l in enumerate(lines) if i>start and l.startswith('  ') and not l.startswith('   ') and l.endswith(':'))
        names=[l.strip().removeprefix('- name: ') for l in lines[start:stop] if l.strip().startswith('- name: ')]
        sequence=tuple(n for n in names if n in old.EXCEL_RELEASE_STEPS)
        assert sequence==old.EXCEL_RELEASE_STEPS,(tag,sequence)
        run,jobs,rid=synthetic(old,head);cases=[]
        for i in range(len(sequence)):
            for j in range(i+1,len(sequence)):
                q=copy.deepcopy(jobs);s=excel(q)['steps'];s[i]['number'],s[j]['number']=s[j]['number'],s[i]['number']
                cases.append(('order',run,q))
        # List order may vary and unrelated step IDs are not required to be
        # contiguous. All physically ordered required steps remain unchanged.
        for seed in range(32):
            q=copy.deepcopy(jobs);s=excel(q)['steps'];s += [{'name':'Optional setup','number':2,'status':'completed','conclusion':'success'},
                                                          {'name':'Optional setup','number':999,'status':'completed','conclusion':'skipped'}]
            random.Random(seed).shuffle(s);cases.append(('valid',run,q))
        # Prior HOLD controls retained, unrelated approval gates untouched.
        for i in range(len(sequence)):
            q=copy.deepcopy(jobs);excel(q)['steps'][i]['conclusion']='skipped';cases.append(('prior_hold',run,q))
        for key,val in [('event','pull_request'),('status','in_progress'),('conclusion','failure'),('head_sha','f'*40)]:
            r={**run,key:val};cases.append(('prior_hold',r,jobs))
        # Formal cumulative source previously lacked the numeric identity guard.
        for value in (True,None,-1,0,'5',5):
            q=copy.deepcopy(jobs);excel(q)['steps'][1]['number']=value;cases.append(('identity',run,q))
        sums={'files':0,'order_old_wrong_accept':0,'order_new_wrong_accept':0,'valid_controls':0,'prior_hold_retained':0,'identity_old_wrong_accept':0,'identity_new_wrong_accept':0}
        with tempfile.TemporaryDirectory(prefix='furu-order-') as d:
            for i,(kind,r,q) in enumerate(cases):
                path=Path(d)/f'case-{i}.json';raw=json.dumps({'run':r,'jobs':q},ensure_ascii=False).encode();path.write_bytes(raw)
                data=json.loads(path.read_text());a=result(old,data['run'],data['jobs'],head,rid);b=result(new,data['run'],data['jobs'],head,rid)
                pass_a=isinstance(a,dict);pass_b=isinstance(b,dict);sums['files']+=1
                if kind=='order':
                    assert pass_a and not pass_b and b.endswith('ORDER_INVALID')
                    sums['order_old_wrong_accept']+=pass_a;sums['order_new_wrong_accept']+=pass_b
                elif kind=='valid':
                    assert pass_a and pass_b and a==b;sums['valid_controls']+=1
                elif kind=='prior_hold':
                    assert not pass_a and not pass_b and a==b;sums['prior_hold_retained']+=1
                else:
                    assert not pass_b and b.endswith('STEP_INCOMPLETE')
                    sums['identity_old_wrong_accept']+=pass_a;sums['identity_new_wrong_accept']+=pass_b
                assert path.read_bytes()==raw
        sums['mandatory_steps']=len(sequence);stats[tag]=sums
    print(json.dumps(stats,sort_keys=True))
if __name__=='__main__': main()
