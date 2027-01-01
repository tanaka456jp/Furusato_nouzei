import copy,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]/'furu-01-1535-root/dedicated'
base=ROOT/'base/tools'; candidate=ROOT/'candidate/tools'
sys.path.insert(0,str(base))
from test_reconcile_salary_only_from_slip import example
def gitblob(p):
 b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
assert gitblob(candidate/'reconcile_salary_only_from_slip.py')=='33c26e3e2bff29da020ef49fad39115df2778c2b'
assert gitblob(candidate/'test_salary_reconciliation_io.py')=='c5ee7962874c5b981483d9fd7a442620b59c562f'
stats={'physical_input_cases':0,'old_duplicate_match':0,'new_duplicate_receipt':0,'normal_equal':0,'existing_holds':0,'blocked_destination_checks':0,'old_broken_symlink_created_target':0}
def cli(variant,s,o):
 return subprocess.run([sys.executable,str(variant/'reconcile_salary_only_from_slip.py'),'--input',str(s),'--summary',str(o),'--min-cases','1'],capture_output=True,text=True)
def record(raw,expected,sample):
 global stats
 with tempfile.TemporaryDirectory(prefix='furu-salary-') as tmp:
  d=Path(tmp);s=d/'input.json';s.write_bytes(raw);o1=d/'base.json';o2=d/'new.json'
  a,b=cli(base,s,o1),cli(candidate,s,o2);stats['physical_input_cases']+=1
  assert s.read_bytes()==raw
  if expected=='dup':
   assert a.returncode==0 and json.loads(o1.read_text())['totals']['MATCH_REFERENCE']==1
   stats['old_duplicate_match']+=1
   assert b.returncode!=0 and not o2.exists() and 'DUPLICATE_CASE_FIELD' in b.stderr
   assert sample not in b.stderr
   stats['new_duplicate_receipt']+=o2.exists()
  else:
   assert a.returncode==b.returncode==(0 if expected=="normal_equal" else 1) and o1.read_bytes()==o2.read_bytes()
   assert json.loads(o2.read_text())['release_decision']=='HOLD'
   stats[expected]+=1
for year in (2025,2026):
 obj=example(year); normal=json.dumps([obj],ensure_ascii=False)
 record(normal.encode(),'normal_equal','')
 record(('\ufeff'+normal).encode(),'normal_equal','')
 record(json.dumps([dict(obj,municipality='unknown')]).encode(),'existing_holds','')
 # First conflicting member gets discarded in ordinary JSON, while final correct
 # value creates reference match; include duplicates at all meaningful levels.
 changes=[('"year": '+str(year),'"year": 1900, "year": '+str(year)),
          ('"one_salary_source": true','"one_salary_source": false, "one_salary_source": true'),
          ('"cohabiting_elderly": 0','"cohabiting_elderly": 2, "cohabiting_elderly": 0'),
          ('"income_tax_withheld": '+str(obj['source']['income_tax_withheld']),'"income_tax_withheld": 1, "income_tax_withheld": '+str(obj['source']['income_tax_withheld'])),
          ('"resident_income_levy": 374500','"resident_income_levy": 1, "resident_income_levy": 374500'),
          ('"municipality": "designated"','"municipality": "PRIVATE_SENTINEL", "municipality": "designated"'),
          ('"family": {','"family": {}, "family": {'),
          ('"source": {','"source": {}, "source": {'),
          ('"confirmations": {','"confirmations": {}, "confirmations": {'),
          ('"workbook": {','"workbook": {}, "workbook": {'),
          ('"salary_gross": 7000000','"salary_gross": 7000000, "salary_gr\\u006fss": 7000000')]
 for left,right in changes:
  raw=normal.replace(left,right,1).encode();assert raw!=normal.encode()
  record(raw,'dup','PRIVATE_SENTINEL')
 # Main source exclusion, existing regular, hardlink, dangling symlink.
 with tempfile.TemporaryDirectory(prefix='furu-dest-') as tmp:
  d=Path(tmp);s=d/'input.json';s.write_text(normal);raw=s.read_bytes()
  for name in ('existing','hardlink','same'):
   out=s if name=='same' else d/name
   if name=='existing':out.write_bytes(b'peer')
   elif name=='hardlink':os.link(s,out)
   before=out.read_bytes();res=cli(candidate,s,out)
   assert res.returncode!=0 and out.read_bytes()==before and s.read_bytes()==raw;stats['blocked_destination_checks']+=1
  old_target=d/'old-missing';old_link=d/'old-link';old_link.symlink_to(old_target)
  assert cli(base,s,old_link).returncode==0 and old_target.exists();stats['old_broken_symlink_created_target']+=1
  target=d/'new-missing';link=d/'new-link';link.symlink_to(target)
  assert cli(candidate,s,link).returncode!=0 and link.is_symlink() and not target.exists();stats['blocked_destination_checks']+=1
print(json.dumps(stats,sort_keys=True))
