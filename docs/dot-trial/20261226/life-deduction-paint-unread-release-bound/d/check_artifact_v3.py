from check_root import cp,run,rid,h,r,jj,p,patch
from pathlib import Path
from tempfile import TemporaryDirectory
class Stop(RuntimeError):pass
def classify(ar):
 with TemporaryDirectory() as td,patch.object(p,'approved_head'),patch.object(p,'api',side_effect=[run,dict(total_count=5,jobs=jj),ar]),patch.object(p,'gh',side_effect=Stop('D_STOP_BEFORE_DOWNLOAD')) as dl:
  try:p.pull_verified_candidate(rid,h,Path(td)/'absent')
  except Stop:
   assert dl.call_count==1 and dl.call_args.args[0:2]==('run','download')
   return 'SCOPED_METADATA_ACCEPTED'
  except ValueError as e:
   assert dl.call_count==0; return str(e)
  else: raise Exception
m=dict(id=70,name=p.RELEASE_ARTIFACT+'_'+str(rid)+'-3',expired=False,workflow_run=dict(id=rid,head_sha=h,head_branch=r.BRANCH))
cpbad=cp(m);cpbad['workflow_run'].pop('id');cpbad['workflow_run'].pop('head_branch')
cases=[]
for match in [cpbad,m]:
 cases.append((dict(total_count=101,artifacts=[match]+[dict(name='other') for _ in range(99)]),'PAGE_INCOMPLETE'))
for count in [None,True,1.0,'1',0,2]:
 cases.append((dict(total_count=count,artifacts=[m]),'PAGE_INCOMPLETE'))
for key,v in [('head_sha','a'*40),('head_branch','not-the-same'),('id',rid+1),('id',float(rid)),('id',False)]:
 a=cp(m);a['workflow_run'][key]=v;cases.append((dict(total_count=1,artifacts=[a]),'MISSING_OR_UNBOUND'))
cases.append((dict(total_count=2,artifacts=[m,dict(m,id=99,expired=True)]),'MISSING_OR_UNBOUND'))
for i in [0,49,99]:
 entries=[dict(id=1000+k,name='other') for k in range(99)];entries.insert(i,cp(m));cases.append((dict(total_count=100,artifacts=entries),'SCOPED_METADATA_ACCEPTED'))
for ar,expect in cases:
 observed=classify(ar);assert expect in observed,(expect,observed)
print('V3',len(cases),'accepted',sum(e=='SCOPED_METADATA_ACCEPTED' for _,e in cases),'rejected',sum(e!='SCOPED_METADATA_ACCEPTED' for _,e in cases))
