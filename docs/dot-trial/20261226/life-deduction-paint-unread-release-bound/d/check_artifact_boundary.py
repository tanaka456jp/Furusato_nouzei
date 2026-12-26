from check_root import cp,run,rid,h,r,jj,p,patch
from pathlib import Path
from tempfile import TemporaryDirectory
with TemporaryDirectory() as td:
 ar=dict(total_count=101,artifacts=[dict(id=70,name=p.RELEASE_ARTIFACT+'_'+str(rid)+'-3',expired=False,workflow_run=dict(head_sha=h))]+[dict(name='other') for _ in range(99)])
 with patch.object(p,'approved_head'),patch.object(p,'api',side_effect=[run,dict(total_count=5,jobs=jj),ar]),patch.object(p,'gh',side_effect=RuntimeError('D_STOP_BEFORE_DOWNLOAD')) as dl:
  try:p.pull_verified_candidate(rid,h,Path(td)/'absent')
  except RuntimeError as e:assert str(e)=='D_STOP_BEFORE_DOWNLOAD'
  else:raise Exception
  assert dl.call_count==1 and dl.call_args.args[0:2]==('run','download')
print('Candidate reaches mocked download with 100 of 101 listed artifacts. Zero real calls.')
