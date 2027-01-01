"""Independent exact audit execution with physical PDFium inputs and peer process path changes."""
import contextlib,hashlib,io,json,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
import fitz
ROOT=Path(__file__).resolve().parents[1]/'furu-01-1535-root/dedicated'
def gitblob(p):
 b=p.read_bytes();return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
assert gitblob(ROOT/'candidate/tools/audit_withholding_reconciliation.py')=='d4a4adbc1abc8d328ae355e309f0ddfb90679c94'
assert gitblob(ROOT/'candidate/tools/test_audit_withholding_snapshot.py')=='89519b04c1bc0879d6db17842c66f5d92ae574fb'
def document(vals):
 with fitz.open() as doc:
  for v in vals:
   p=doc.new_page(width=595.28,height=841.89)
   p.insert_text((42,20),'令和８年分 給与所得の源泉徴収票',fontname='japan',fontsize=11)
   for i,(k,n) in enumerate((('G04',1440000),('G05',700000),('G06',1040000),('G08',v),('G26',0),('G46',1040000))):
    p.insert_text((45,55+20*i),k,fontsize=11);p.insert_text((120,55+20*i),str(n),fontsize=11)
  return doc.tobytes(garbage=4,deflate=True)
def run(tag,s,p,phase):
 # Separate exact product module in subprocess mode; peer mutation itself is
 # another subprocess and no access beyond this temporary directory.
 sys.path.insert(0,str(ROOT/tag/'tools'))
 import audit_withholding_reconciliation as a, withholding_reader as r
 rc0,re0=r.pdf_page_count,r.extract;reads=0
 def peer():
  if phase=='stable':return
  action="from pathlib import Path; import os,sys; s,p=map(Path,sys.argv[1:3]); s.unlink() if sys.argv[3]=='remove_after_count' else os.replace(p,s)"
  subprocess.run([sys.executable,'-c',action,s,p,phase],check=True)
 def count(*aa,**kw):
  result=rc0(*aa,**kw)
  if phase.endswith('after_count'):peer()
  return result
 def extract(*aa,**kw):
  nonlocal reads
  result=re0(*aa,**kw);reads+=1
  if phase=='replace_after_first' and reads==1:peer()
  return result
 out=io.StringIO()
 try:
  with patch.object(r,'pdf_page_count',count),patch.object(r,'extract',extract),patch.object(sys,'argv',['audit','--input',str(s),'--all-pages']),contextlib.redirect_stdout(out):
   code=a.main()
  status='done'
 except (ValueError,OSError,RuntimeError,IndexError) as ex:
  status=type(ex).__name__;code=None
 lines=out.getvalue().splitlines()
 print(json.dumps({'status':status,'code':code,'summary':next((x for x in lines if x.startswith('SUMMARY=')),None),'reads':reads,'tax_values_not_printed':all('1440000' not in x and '700000' not in x for x in lines)}))
if len(sys.argv)>1:run(*sys.argv[1:]);sys.exit()
cases=[
 ((0,1000,0),(0,),'replace_after_count'),
 ((0,0),(1000,1000,1000),'replace_after_count'),
 ((1000,0,1000),(0,0,0),'replace_after_first'),
 ((0,1000,0),(0,0,0),'replace_after_first'),
 ((0,1000,1000),(0,0),'remove_after_count'),
 ((0,1000,0),(0,0),'stable'),
 ((0,0,0),(1000,1000,1000),'stable'),
]
stats={'physical_pairs':0,'old_wrong_or_failed':0,'new_wrong_or_failed':0,'stable_controls':0}
for original,replacement,phase in cases:
 with tempfile.TemporaryDirectory(prefix='furu-audit-peer-') as d:
  path=Path(d);res={}
  for tag in ('base','candidate'):
   source=path/(tag+'.pdf');other=path/(tag+'-replacement.pdf');raw=document(original);peer=document(replacement)
   source.write_bytes(raw);other.write_bytes(peer)
   res[tag]=json.loads(subprocess.check_output([sys.executable,__file__,tag,str(source),str(other),phase],text=True))
   if phase=='remove_after_count':assert not source.exists()
   elif phase=='stable':assert source.read_bytes()==raw and other.read_bytes()==peer
   else:assert source.read_bytes()==peer and not other.exists()
  expected=f'SUMMARY={len(original)} MATCH={original.count(0)} NOT_COMPARABLE=0 MISMATCH={len(original)-original.count(0)}'
  def valid(x):return x['status']=='done' and x['summary']==expected and x['reads']==len(original) and x['tax_values_not_printed'] and x['code']==int(any(original))
  stats['physical_pairs']+=1;stats['old_wrong_or_failed']+=not valid(res['base']);stats['new_wrong_or_failed']+=not valid(res['candidate'])
  assert valid(res['candidate']),res
  if phase=='stable':assert valid(res['base']);stats['stable_controls']+=1
  else:assert not valid(res['base']),res
print(json.dumps(stats,sort_keys=True))
