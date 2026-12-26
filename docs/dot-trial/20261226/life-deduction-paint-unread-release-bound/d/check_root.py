from copy import deepcopy as cp
from unittest.mock import patch
from pathlib import Path
import release_readiness as r
import publish_excel_release as p
h='f'*40;rid=100
u={'type':'User','login':'x'}
repo={'full_name':r.REPOSITORY}
run={'id':rid,'run_attempt':3,'head_sha':h,'head_branch':r.BRANCH,'event':'workflow_dispatch','path':'.github/workflows/workbook.yml','status':'completed','conclusion':'success','repository':repo,'head_repository':repo,'actor':u,'triggering_actor':u,'pull_requests':[{'number':r.RELEASE_PR,'head':{'ref':r.BRANCH,'repo':{'name':'Furusato_nouzei'}}}]}
jj=[dict(id=10+i,name=n,run_id=rid,run_attempt=3,head_sha=h,status='completed',conclusion='success') for i,n in enumerate(r.RELEASE_JOBS)]
def ex(j):return next(x for x in j if x['name']=='excel')
ex(jj).update(runner_name=r.PC1,labels=['self-hosted','Windows','furusato-excel'],steps=[dict(number=10+i,name=n,status='completed',conclusion='success') for i,n in enumerate(r.EXCEL_RELEASE_STEPS)])
def ok(j):
 try:r.validate_github(run,j,h,rid);return True
 except ValueError:return False
n=0
for field,val in [('run_id',100.0),('run_attempt',3.0),('status','queued'),('id',False),('id','18')]:
 for i in range(5):
  j=cp(jj);j[i][field]=val;assert not ok(j);n+=1
for k in range(len(ex(jj)['steps'])):
 for c in ['neutral','timed_out','action_required']:
  j=cp(jj);s=ex(j)['steps'][k];ex(j)['steps'].insert(0, dict(s,number=923,conclusion=c))
  assert not ok(j);n+=1
for j in [jj,jj[::-1]]:
 z=cp(j);ex(z)['steps'].reverse();assert ok(z);n+=1
np=0
for v,vv in [(None,jj),(True,jj),(5.0,jj),(4,jj[:4]),(5,jj[:4]),(6,jj+[{}]),(6,jj),(5,jj+[{}])]:
 with patch.object(p,'approved_head'),patch.object(p,'api',side_effect=[run,dict(total_count=v,jobs=vv)]):
  try:p.pull_verified_candidate(rid,h,Path('/not_written'))
  except ValueError as e:assert 'PAGE_INCOMPLETE' in str(e)
  else:assert False
 np+=1
print('root',n,'page',np)
