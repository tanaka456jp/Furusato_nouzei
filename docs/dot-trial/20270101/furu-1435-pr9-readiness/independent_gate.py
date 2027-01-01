import importlib.util,sys,copy,json
def mod(path):
 s=importlib.util.spec_from_file_location('r'+str(len(sys.modules)),path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
a,b=map(mod,sys.argv[1:3])
H='a'*40;rid=142
run={'id':rid,'head_sha':H,'head_branch':a.BRANCH,'event':'workflow_dispatch','path':'.github/workflows/workbook.yml','status':'completed','conclusion':'success','repository':{'full_name':a.REPOSITORY},'head_repository':{'full_name':a.REPOSITORY},'actor':{'type':'User','login':'tanaka456jp'},'triggering_actor':{'type':'User','login':'tanaka456jp'},'pull_requests':[{'number':9,'head':{'ref':a.BRANCH,'sha':H,'repo':{'name':'Furusato_nouzei'}}}],'run_attempt':1}
jobs=[{'id':i+201,'name':n,'run_id':rid,'head_sha':H,'run_attempt':1,'status':'completed','conclusion':'success'} for i,n in enumerate(a.RELEASE_JOBS)]
ex=next(j for j in jobs if j['name']=='excel');ex.update(runner_name=a.PC1,labels=['self-hosted','Windows','furusato-excel'],steps=[{'number':i+1,'name':n,'status':'completed','conclusion':'success'} for i,n in enumerate(a.EXCEL_RELEASE_STEPS)])
def passes(m,r,js):
 try:m.validate_github(r,js,H,rid);return True
 except (ValueError,RuntimeError,TypeError,AttributeError,KeyError):return False
assert passes(a,run,jobs)
assert passes(b,run,jobs)
n=0
for mutation in ['wrong_status','bool_attempt','duplicate_job_id','missing_job_id','zero_job_id','duplicate_step_number','missing_step_number','duplicate_failed_step','duplicate_skipped_step','duplicate_in_progress_step']:
 for j in range(len(jobs)):
  r=copy.deepcopy(run);js=copy.deepcopy(jobs);e=next(k for k in js if k['name']=='excel')
  if mutation=='wrong_status':js[j]['status']='in_progress'
  elif mutation=='bool_attempt':js[j]['run_attempt']=True
  elif mutation=='duplicate_job_id':js[j]['id']=js[(j+1)%len(js)]['id']
  elif mutation=='missing_job_id':del js[j]['id']
  elif mutation=='zero_job_id':js[j]['id']=0
  elif mutation=='duplicate_step_number':e['steps'][-1]['number']=1
  elif mutation=='missing_step_number':del e['steps'][-1]['number']
  else:
   c=copy.deepcopy(e['steps'][j%len(e['steps'])]);c['number']=99;c['conclusion']={'duplicate_failed_step':'failure','duplicate_skipped_step':'skipped','duplicate_in_progress_step':None}[mutation];c['status']='in_progress' if mutation=='duplicate_in_progress_step' else 'completed';e['steps'].append(c)
  assert passes(a,r,js),mutation
  assert not passes(b,r,js),mutation
  n+=1
for p,val in [('event','pull_request'),('head_sha','b'*40),('conclusion','failure')]:
 r=copy.deepcopy(run);r[p]=val
 assert not passes(a,r,jobs) and not passes(b,r,jobs)
r=copy.deepcopy(run);r['actor']['login']='someone-else';assert not passes(a,r,jobs) and not passes(b,r,jobs)
r=copy.deepcopy(run);r['pull_requests'][0]['head']['sha']='b'*40;assert not passes(a,r,jobs) and not passes(b,r,jobs)
print('independent synthetic metadata:',n,'old false accepts -> rejected; 1 positive + 5 existing core negative controls preserved')
