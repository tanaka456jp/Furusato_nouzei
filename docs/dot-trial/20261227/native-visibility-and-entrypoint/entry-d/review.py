from pathlib import Path
import hashlib, ast, json, sys, csv, tempfile, subprocess
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent.parent/'furu-27-1235-root'; C=ROOT/'candidate'; B=ROOT/'base'
names=['tools/test_withholding_bridge_atomic.py','tools/test_withholding_cli_atomic.py','tools/test_batch_zero_filing_note.py','tools/test_oracle_resident_basic_tiers.py','docs/dot-trial/20261219/test_pretest_capture_diagnostic.py']
sha=['b36ead3eba44e85727adc48ddaa14a42e8910974','037319ef','8a09de3b','dd4105f9','3f03d161']
checks=[]
for n,h in zip(names,sha):
 a=(C/n).read_bytes(); b=(B/n).read_bytes()
 git=hashlib.sha1(b'blob '+str(len(a)).encode()+b'\x00'+a).hexdigest();assert git.startswith(h)
 if n!=names[0]:
  assert a.startswith(b)
  extra=ast.parse(a[len(b):]);assert ast.dump(extra)==ast.dump(ast.parse('if __name__=="__main__":\n unittest.main(verbosity=2)'))
 else:
  def methods(s):return {x.name:ast.dump(x) for c in ast.parse(s).body if isinstance(c,ast.ClassDef) for x in c.body if isinstance(x,ast.FunctionDef)}
  am,bm=methods(a),methods(b)
  assert set(bm)<=set(am) and len(am)==len(bm)+1 and [m for m in bm if bm[m]!=am[m]]==['test_late_metadata_failure_preserves_preexisting_target_and_no_scratch']
 checks.append(dict(path=n,blob=git,regression_count=sum(isinstance(x,ast.FunctionDef) and x.name.startswith('test_') for x in ast.walk(ast.parse(a)))))
sys.path.insert(0,str(C/'tools'))
import withholding_reader as w
raw=csv.writer
class SaveRows:
 def __init__(self,*a,**kw): self.real=raw(*a,**kw)
 def writerow(self,row):
  log.append(row[0]);return self.real.writerow(row)
 def writerows(self,rows):
  for row in rows:self.writerow(row)
variants=0
for exists in [True,False]:
 with tempfile.TemporaryDirectory() as d:
  target=Path(d)/'temp.tsv';sentinel=b'UNRELATED\x00OLD'; log=[]
  if exists:target.write_bytes(sentinel)
  def fail(name):
   assert name=='京都市' and log[-1]=='MUNI_CLASS';assert any(t.name.endswith('.tmp') for t in Path(d).iterdir())
   raise KeyError('FAULT_MARKER')
  with patch.object(w.csv,'writer',SaveRows),patch.object(w,'encode_municipality_name',fail):
   try:w.write_bridge({'status':'READY_FOR_CROSSCHECK','year':2025,'warnings':[],'fields':{},'municipality_hint':{'name':'京都市','class':'DESIGNATED'}},target)
   except KeyError as e:assert e.args==('FAULT_MARKER',)
   else:raise AssertionError('no exception')
  assert target.exists()==exists and (not exists or target.read_bytes()==sentinel)
  assert set(Path(d).iterdir())==({target} if exists else set())
  variants+=1
p=subprocess.run([sys.executable,str(C/names[0])],cwd=C,capture_output=True,text=True)
assert p.returncode==0 and 'Ran 6 tests' in p.stderr and p.stderr.rstrip().endswith('OK')
print(json.dumps(dict(files=checks,append_only=4,independent_fault_variants=variants,real_stage_row=log[-1],bridge_direct='6/6',no_other_suite_rerun=True),ensure_ascii=False,indent=1))
