"""Independent synthetic ZIP receipt CLI create-only test; no actual release."""
import pathlib,importlib.util,hashlib,zipfile,tempfile,os,json,sys,contextlib,io
from unittest.mock import patch
base=pathlib.Path(__file__).resolve().parents[1]/'furu-jan2-root/package-output/candidate/tools'
p=base/'verify_distribution_integrity.py';b=p.read_bytes();oid=hashlib.sha1(b'blob '+str(len(b)).encode()+b'\0'+b).hexdigest();assert oid=='f4ba4338d3cfe14ce0bc986364fb754d46a0b2c3'
s=importlib.util.spec_from_file_location('out_candidate',p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
results=[]
for mode in ('fresh','self','relative-self','symlink-to-source','dangling-symlink','hardlink-source','existing-peer','late-peer'):
 with tempfile.TemporaryDirectory(prefix='FURU-D-test-output-') as d:
  d=pathlib.Path(d); pkg=d/'synthetic.zip'; rec=d/'receipt.json';peer=d/'peer.json'
  with zipfile.ZipFile(pkg,'w',zipfile.ZIP_STORED) as z:
   for i,k in enumerate(sorted(m.REQUIRED)):z.writestr(k,('synthetic '+str(i)).encode())
  before=pkg.read_bytes();digest=hashlib.sha256(before).hexdigest()
  if mode=='self':out=pkg
  elif mode=='relative-self':out=d/'sub'/'..'/'synthetic.zip';(d/'sub').mkdir()
  elif mode=='symlink-to-source':rec.symlink_to(pkg);out=rec
  elif mode=='dangling-symlink':rec.symlink_to(peer);out=rec
  elif mode=='hardlink-source':os.link(pkg,rec);out=rec
  elif mode=='existing-peer':rec.write_bytes(b'peer sentinel');out=rec
  else:out=rec
  def inspect(*a,**kw):
   receipt=original(*a,**kw)
   if mode=='late-peer':rec.write_bytes(b'late sentinel')
   return receipt
  original=m.inspect_package;error=None;ret=None
  with patch.object(m,'inspect_package',side_effect=inspect),patch.object(sys,'argv',['prog',str(pkg),'--expected-sha256',digest,'--output',str(out)]),contextlib.redirect_stdout(io.StringIO()) as log:
   try:ret=m.main()
   except ValueError as e:error=str(e)
  assert pkg.read_bytes()==before
  if mode=='fresh':
   assert ret==0 and json.loads(rec.read_text())['archive_sha256']==digest and json.loads(rec.read_text())['release_decision']=='HOLD'
  else:
   assert error=='REFUSE_TO_OVERWRITE_EXISTING_INTEGRITY_OUTPUT' and ret is None
   if mode=='existing-peer':assert rec.read_bytes()==b'peer sentinel'
   if mode=='late-peer':assert rec.read_bytes()==b'late sentinel'
   if mode=='dangling-symlink':assert rec.is_symlink() and not peer.exists()
  results.append(dict(mode=mode,code=error or 'FRESH_HOLD_RECEIPT',original_preserved=True))
print(json.dumps(dict(sha=oid,results=results,windows='NOT_RUN'),indent=2))
