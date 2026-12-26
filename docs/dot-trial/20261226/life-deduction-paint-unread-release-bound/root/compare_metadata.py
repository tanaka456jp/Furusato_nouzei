import importlib.util,json,copy
from pathlib import Path
here=Path(__file__).parent
def load(tag):
    s=importlib.util.spec_from_file_location(tag,here/tag/'tools/release_readiness.py')
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
old,new=load('base'),load('candidate')
h='a'*40; rid=10
run={'id':rid,'run_attempt':1,'head_sha':h,'head_branch':new.BRANCH,'event':'workflow_dispatch','path':'.github/workflows/workbook.yml','status':'completed','conclusion':'success','repository':{'full_name':new.REPOSITORY},'head_repository':{'full_name':new.REPOSITORY},'actor':{'type':'User','login':'synthetic'},'triggering_actor':{'type':'User','login':'synthetic'},'pull_requests':[{'number':5,'head':{'ref':new.BRANCH,'repo':{'name':'Furusato_nouzei'}}}]}
jobs=[{'id':i+100,'name':name,'run_id':rid,'run_attempt':1,'head_sha':h,'status':'completed','conclusion':'success'} for i,name in enumerate(new.RELEASE_JOBS)]
def excel(j):return next(x for x in j if x['name']=='excel')
excel(jobs).update(runner_name=new.PC1,labels=['Windows','self-hosted','furusato-excel'],steps=[{'name':n,'number':2*i+1,'status':'completed','conclusion':'success'} for i,n in enumerate(new.EXCEL_RELEASE_STEPS)])
def verdict(m,j,r=run):
    try:m.validate_github(r,j,h,rid);return True
    except ValueError:return False
cases=[('normal',jobs,True)]
for step in new.EXCEL_RELEASE_STEPS:
    for status,concl in [('completed','failure'),('completed','cancelled'),('completed','skipped'),('in_progress',None),('completed','success')]:
        j=copy.deepcopy(jobs);excel(j)['steps'].append({'number':999,'name':step,'status':status,'conclusion':concl});cases.append(('duplicate-'+str(concl),j,False))
for field,value in [('id',jobs[0]['id']),('id',0),('id',True),('status','in_progress'),('run_attempt',True)]:
    j=copy.deepcopy(jobs);j[-1][field]=value;cases.append((field,j,False))
for num in [1,True,0,None]:
    j=copy.deepcopy(jobs);excel(j)['steps'][1]['number']=num;cases.append(('step-number',j,False))
j=copy.deepcopy(jobs);excel(j)['steps'].extend([{'name':'optional','number':999,'status':'completed','conclusion':'skipped'},{'name':'optional','number':1000,'status':'completed','conclusion':'success'}]);cases.append(('optional',j,True))
results=[]
for label,j,want in cases:
    b=verdict(old,j);a=verdict(new,j);assert a==want,(label,a,want)
    results.append((label,b,a,want))
print(json.dumps({'cases':len(results),'valid_controls':sum(r[3] for r in results),'old_false_accept':sum(r[1] and not r[3] for r in results),'new_false_accept':sum(r[2] and not r[3] for r in results),'old_false_reject':sum(not r[1] and r[3] for r in results),'new_false_reject':sum(not r[2] and r[3] for r in results)},indent=2))
