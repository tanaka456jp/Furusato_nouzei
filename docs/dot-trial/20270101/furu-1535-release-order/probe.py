import pathlib,sys,importlib.util,json,itertools,copy,random
from collections import Counter
p=pathlib.Path(__file__).parent;root=pathlib.Path('furu-01-1535-e')
def load(path,name):
 spec=importlib.util.spec_from_file_location(name,path); q=importlib.util.module_from_spec(spec);sys.modules[name]=q;spec.loader.exec_module(q);return q
results=[]
for lane in ['dedicated','formal','actual']:
 old=load(root/'base'/lane/'tools/release_readiness.py',lane+'old')
 new=load(root/'candidate'/lane/'tools/release_readiness.py',lane+'new')
 assert old.EXCEL_RELEASE_STEPS==new.EXCEL_RELEASE_STEPS
 head='a'*40;rid=111
 run={"id":rid,"run_attempt":2,"head_sha":head,"head_branch":new.BRANCH,"event":"workflow_dispatch","path":".github/workflows/workbook.yml","status":"completed","conclusion":"success","repository":{"full_name":new.REPOSITORY},"head_repository":{"full_name":new.REPOSITORY},"actor":{"type":"User","login":"tanaka456jp"},"triggering_actor":{"type":"User","login":"tanaka456jp"},"pull_requests":[{"number":new.RELEASE_PR,"head":{"ref":new.BRANCH,"sha":head,"repo":{"name":"Furusato_nouzei"}}}]}
 jobs=[{"id":101+i,"name":name,"run_id":rid,"run_attempt":2,"head_sha":head,"status":"completed","conclusion":"success"} for i,name in enumerate(new.RELEASE_JOBS)]
 idx=next(i for i,j in enumerate(jobs) if j['name']=='excel')
 steps=[{"number":7+3*i,"name":name,"status":"completed","conclusion":"success"} for i,name in enumerate(new.EXCEL_RELEASE_STEPS)]
 steps += [{"number":1,"name":"Optional setup","status":"completed","conclusion":"success"},{"number":2,"name":"Optional","status":"completed","conclusion":"skipped"},{"number":999,"name":"Optional","status":"completed","conclusion":"success"}]
 jobs[idx].update(runner_name=new.PC1,labels=["Windows","furusato-excel","self-hosted"],steps=steps)
 n=len(new.EXCEL_RELEASE_STEPS)
 def test(label,mutator,expected):
  jr=copy.deepcopy(jobs);rr=copy.deepcopy(run);st=jr[idx]['steps'];mutator(st,jr,rr)
  f=p/'files'/f'{lane}-{len(results)}.json';f.write_text(json.dumps({'run':rr,'jobs':jr}))
  r=json.loads(f.read_text())
  def call(mod):
   try:return ['PASS',mod.validate_github(r['run'],r['jobs'],head,rid)]
   except Exception as e:return ['HOLD',str(e)]
  before,after=call(old),call(new);assert after[0]==expected,(lane,label,before,after)
  results.append({"lane":lane,"label":label,"old":before,"new":after})
 test('normal',lambda *x:None,'PASS')
 test('normal reverse payload presentation',lambda s,j,r:s.reverse(),'PASS')
 for seed in range(5):
  test('normal shuffled presentation '+str(seed),lambda s,j,r:random.Random(seed).shuffle(s),'PASS')
 for i,j in itertools.combinations(range(n),2):
  def swap(st,*_):
   st[i]['number'],st[j]['number']=st[j]['number'],st[i]['number']
  test(f'number swaps {i}/{j}',swap,'HOLD')
 for i in range(n):
  def dupname(st,*_):st.append({**st[i],"number":500,"conclusion":"failure"})
  test(f'duplicate failed name {i}',dupname,'HOLD')
 for val in [None,True,False,0,-1,"7",7.0,steps[1]['number']]:
  def invalid(st,*_):st[0]['number']=val
  test(f'invalid ID {val!r}',invalid,'HOLD')
 for i in range(n):
  def missing(st,*_):st.pop(i)
  test(f'missing {i}',missing,'HOLD')
 print(lane,n,Counter((x['old'][0],x['new'][0]) for x in results if x['lane']==lane))
(p/'result.json').write_text(json.dumps(results,indent=2))
