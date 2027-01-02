"""Independent deterministic mutations of exclusively owned synthetic ZIPs; no production files."""
import pathlib,importlib.util,hashlib,zipfile,tempfile,os,json,io
from unittest.mock import patch
base=pathlib.Path(__file__).resolve().parents[1]/'furu-jan2-b'
def load(kind):
 p=base/kind/'tools'/'verify_distribution_integrity.py';b=p.read_bytes();oid=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest()
 s=importlib.util.spec_from_file_location(kind,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
 return m,oid
o,oh=load('base');n,nh=load('candidate');assert oh=='a5e0e8958d3851344ead32deeccc4218f8e6a81b' and nh=='0cb7f24dbe208eae76c5f356f513cf94cda72817'
real_path_open=pathlib.Path.open
def sha(x):return hashlib.sha256(x).hexdigest()
def contents(marker,large):
 return {k:(marker*(large if i==0 else 5+i)) for i,k in enumerate(sorted(n.REQUIRED))}
def write(p,vals):
 with zipfile.ZipFile(p,'w',zipfile.ZIP_STORED) as z:
  for k,v in vals.items():z.writestr(k,v)
class ReadHook:
 def __init__(self,raw,mutate):self.raw=raw;self.go=mutate
 def __enter__(self):self.raw.__enter__();return self
 def __exit__(self,*args):return self.raw.__exit__(*args)
 def read(self,*args):
  b=self.raw.read(*args)
  if self.go:
   x=self.go;self.go=None;x()
  return b
 def __getattr__(self,k):return getattr(self.raw,k)
records=[]
for mode in ('stable','same-size-replace-during-capture','mtime-only-during-capture','grow-during-capture'):
 for tag,m in [('old',o),('candidate',n)]:
  with tempfile.TemporaryDirectory(prefix='furu-d-synthetic-') as d:
   p=pathlib.Path(d)/'pkg.zip';q=p.with_name('replacement.zip');v=contents(b'A',1_500_000);alt=contents(b'B',1_500_000)
   write(p,v);write(q,alt);archsha=sha(p.read_bytes())
   def mutate():
    if mode.startswith('same'):os.replace(q,p)
    elif mode.startswith('mtime'):
     f=p.stat();os.utime(p,ns=(f.st_atime_ns,f.st_mtime_ns+3_000_000_000))
    elif mode.startswith('grow'):
     with real_path_open(p,'ab') as f:f.write(b'after capture start')
   def open_patch(self,*args,**kwargs):
    raw=real_path_open(self,*args,**kwargs)
    if self==p and args and args[0]=='rb':return ReadHook(raw,mutate)
    return raw
   result=None;failure=None
   with patch.object(pathlib.Path,'open',open_patch):
    try:result=m.inspect_package(p,archsha)
    except (ValueError,zipfile.BadZipFile) as e:failure=str(e)
   if mode=='stable':
    assert result and result['member_sha256']=={k:sha(v) for k,v in v.items()} and result['archive_sha256']==archsha and result['release_decision']=='HOLD'
   elif tag=='candidate':assert failure=='PACKAGE_CHANGED_DURING_INSPECTION'
   elif mode.startswith('same'):assert result and result['member_sha256']=={k:sha(v) for k,v in alt.items()} and result['archive_sha256']==archsha
   records.append(dict(mode=mode,version=tag,outcome='HOLD' if failure else 'RECEIPT_HOLD',failure=failure))
# A real >8 MiB stored ZIP must naturally roll private spool, close it and give exact digests.
with tempfile.TemporaryDirectory(prefix='furu-d-synthetic-') as d:
 p=pathlib.Path(d)/'big.zip';v=contents(b'A',9*1024*1024);write(p,v);arch=sha(p.read_bytes())
 real=n.tempfile.SpooledTemporaryFile;opened=[]
 def observe(*a,**kw):x=real(*a,**kw);opened.append(x);return x
 with patch.object(n.tempfile,'SpooledTemporaryFile',side_effect=observe):
  z=n.inspect_package(p,arch)
 assert z['member_sha256']=={k:sha(v) for k,v in v.items()} and z['archive_sha256']==arch and opened[0]._rolled and opened[0].closed
 records.append(dict(mode='natural-rollover',version='candidate',outcome='RECEIPT_HOLD',bytes=p.stat().st_size))
print(json.dumps(dict(old=oh,new=nh,records=records,windows='NOT_RUN'),indent=2))
