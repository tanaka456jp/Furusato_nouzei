from pathlib import Path
import tempfile,sys,os,hashlib,json,importlib.util,collections
from unittest.mock import patch
d=Path(__file__).resolve().parent;prev=d.parent/'furu-jan2-1935-c';p=d.parent/'furu-jan2-2035-c'
lane=sys.argv[1];sys.path[:0]=[str(p/lane/'tools'),str(prev/lane/'tools')]
import publish_excel_release as m
results=[]
with tempfile.TemporaryDirectory(dir=d) as td:
 root=Path(td);f=root/'candidate.json'
 for kind in ['normal','bom','limit_exact','empty','oversize','symlink','dir','fifo','removed_before_open','changed_during_read','same_size_replace','rewrite_same_length']:
  if f.is_dir() and not f.is_symlink():f.rmdir()
  else:f.unlink(missing_ok=True)
  raw=b'{"status":"PASS","synthetic":true}'
  if kind=='bom':raw=b'\xef\xbb\xbf'+raw
  elif kind=='limit_exact':raw=raw+b' '*(m.MAX_CI_RECEIPT_BYTES-len(raw))
  elif kind=='empty':raw=b''
  elif kind=='oversize':raw=b' '* (m.MAX_CI_RECEIPT_BYTES+1)
  if kind=='symlink':
   other=root/'peer.json';other.write_bytes(raw);f.symlink_to(other)
  elif kind=='dir':f.mkdir()
  elif kind=='fifo':os.mkfifo(f)
  else:f.write_bytes(raw)
  fopen=os.open;fdopen=os.fdopen
  def open_hook(path,flags,*args,**kwargs):
   if kind=='removed_before_open' and Path(path)==f:f.unlink()
   return fopen(path,flags,*args,**kwargs)
  class Wrap:
   def __init__(self,fd,*args,**kwargs):self.real=fdopen(fd,*args,**kwargs)
   def __enter__(self):self.real.__enter__();return self
   def __exit__(self,*args):return self.real.__exit__(*args)
   def fileno(self):return self.real.fileno()
   def read(self,*args):
    out=self.real.read(*args)
    if kind=='changed_during_read':
     with f.open('ab') as stream:stream.write(b' ')
    elif kind=='same_size_replace':
     replacement=root/'replacement.json';replacement.write_bytes(raw.replace(b'PASS',b'FAIL'));os.replace(replacement,f)
    elif kind=='rewrite_same_length':f.write_bytes(raw.replace(b'PASS',b'FAIL'))
    return out
  try:
   with patch.object(m.os,'open',open_hook),patch.object(m.os,'fdopen',Wrap):
    got=m.capture_ci_candidate_receipt(f)
   assert got==raw
   ok=True;reason=''
  except (ValueError,OSError) as e:ok=False;reason=str(e)
  assert ok==(kind in ('normal','bom','limit_exact')),(lane,kind,ok,reason)
  results.append(dict(kind=kind,ok=ok,reason=reason))
(d/f'c-capture-{lane}.json').write_text(json.dumps(results));print(lane,len(results),collections.Counter(x['ok'] for x in results))
