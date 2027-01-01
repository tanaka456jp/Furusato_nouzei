from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import importlib.util,json,csv,io
def module(n,p):
 s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def run(m,root,mode,index):
 py=root/'py';py.mkdir();(py/'LICENSE.txt').write_bytes(b'PY LICENSE')
 wheels={};targets=[]
 for name in m.RUNTIME_WHEELS:
  loc=root/name;prefix=Path(name+'-0.0.dist-info')
  entries=[prefix/'LICENSE',prefix/'licenses'/'NOTICE']
  if name=='pypdfium2':entries.append(prefix/'licenses'/'BUILD_LICENSES'/'LICENSE')
  for i,x in enumerate(entries):
   path=loc/x;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes((f'{name} license {i}').encode());targets.append(path)
  wheels[name]=SimpleNamespace(files=entries,version='0.0',locate_file=lambda entry,loc=loc:loc/entry)
  wheel=wheels[name]
  def record_text(filename,wheel=wheel):
   if filename!="RECORD":return None
   buf=io.StringIO();csv.writer(buf).writerows((e.as_posix(),"","") for e in wheel.files);return buf.getvalue()
  wheel.read_text=record_text
 if index==-1:target=py/'LICENSE.txt'
 elif index>=0:target=targets[index]
 else:target=None
 if mode=='missing':target.unlink()
 elif mode=='directory':target.unlink();target.mkdir()
 elif mode=='empty':target.write_bytes(b'')
 elif mode=='bom':target.write_bytes(b'\xef\xbb\xbf')
 elif mode=='multi_bom':target.write_bytes(b'\xef\xbb\xbf'*2)
 elif mode=='mixed_bom':target.write_bytes(b'\xef\xbb\xbf \t\xef\xbb\xbf')
 elif mode=='space':target.write_bytes(b' \t\n')
 else:assert mode=='normal'
 output=root/'out.txt'
 try:
  with patch.object(m.sys,'base_prefix',str(py)),patch.object(m,'distribution',side_effect=wheels.__getitem__):
   m.build_notice('a'*40,output)
 except (OSError,ValueError):assert not output.exists();return None
 return output.read_bytes()
results={}
for tree in ('ded','formal'):
 old=module(tree+'_old',Path(tree)/'collect_reader_notices.orig.py')
 new=module(tree+'_new',Path(tree)/'collect_reader_notices.py')
 counts={'old_incomplete_PASS_to_HOLD':0,'old_rejections_retained':0,'normal_bytes_exact':0}
 for index in range(-1,9):
  for mode in ('missing','directory','empty','bom','multi_bom','mixed_bom','space'):
   with TemporaryDirectory() as a,TemporaryDirectory() as b:
    v0=run(old,Path(a),mode,index);v1=run(new,Path(b),mode,index)
    assert v1 is None
    counts['old_incomplete_PASS_to_HOLD' if v0 is not None else 'old_rejections_retained']+=1
 with TemporaryDirectory() as a,TemporaryDirectory() as b:
  assert run(old,Path(a),'normal',0)==run(new,Path(b),'normal',0);counts['normal_bytes_exact']=1
 results[tree]=counts
print(json.dumps(results))
