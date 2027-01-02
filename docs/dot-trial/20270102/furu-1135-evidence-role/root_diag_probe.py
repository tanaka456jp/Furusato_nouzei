"""Independent actual synthetic evidence-file diagnostic comparison; no package or live release."""
import sys,pathlib,tempfile,hashlib,json,errno
from unittest.mock import patch
root=pathlib.Path(sys.argv[1]).resolve()
sys.path.insert(0,str(root))
from prepare_official_excel_release import _candidate_evidence
from release_readiness import read_evidence
s=(root/'prepare_official_excel_release.py').read_bytes()
h=hashlib.sha1(b'blob '+str(len(s)).encode()+b'\0'+s).hexdigest()
assert h in ('dfa1cb453487b9e795b0012fcb8a3b3d6e094c44','45459a786b91fc14531be42e70cea0e37360d288')
counts=dict(normal=0,new_role=0,unchanged_invalid=0,io_role=0)
roles=['audit.json','release_runner.json','excel_before_signing.json']
with tempfile.TemporaryDirectory(prefix='PRIVATE_TEST_DO_NOT_PRINT_') as d:
 path=pathlib.Path(d)
 for role in roles:
  for v in (b'{}',b'\xef\xbb\xbf{"status":"PASS"}',b'{"nested":{"values":[1,2]}}'):
   x=path/'data';x.write_bytes(v)
   assert _candidate_evidence(x,role)==read_evidence(x)
   counts['normal']+=1
  for name,mode in (('absent','absent'),('dir','dir'),('empty','empty'),('big','big')):
   x=path/(name+role)
   if mode=='dir':x.mkdir()
   if mode=='empty':x.touch()
   if mode=='big':
    with x.open('wb') as f:f.truncate(2_000_001)
   try:_candidate_evidence(x,role);assert False
   except ValueError as e:assert str(e)=='RELEASE_EVIDENCE_FILE_MISSING_OR_OVERSIZED:'+role and d not in str(e)
   counts['new_role']+=1
  for v in (b'[]',b'{"x":1,"x":2}',b'{',b'{"x":NaN}'):
   x=path/'data';x.write_bytes(v)
   try:read_evidence(x)
   except Exception as old:
    try:_candidate_evidence(x,role);assert False
    except Exception as new:assert type(new) is type(old) and str(new)==str(old)
    counts['unchanged_invalid']+=1
   else:assert read_evidence(x)==_candidate_evidence(x,role);counts['normal']+=1
  for error in (PermissionError(errno.EACCES,'private',d),FileNotFoundError(errno.ENOENT,'private',d),OSError(errno.EIO,'private',d)):
   with patch('release_readiness.read_evidence',side_effect=error):
    try:_candidate_evidence(x,role);assert False
    except ValueError as e:assert role in str(e) and d not in str(e)
    counts['io_role']+=1
print(json.dumps(dict(hash=h,counts=counts,publication='NOT_RUN')))
