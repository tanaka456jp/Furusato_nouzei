"""Independent deterministic physical synthetic package path swap; no release.
Run against one lane's exact verifier/test source directory.
"""
import sys,pathlib,tempfile,zipfile,hashlib,os,json
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(sys.argv[1]).resolve()))
import verify_excel_release_candidate as m
import test_excel_release_candidate as fx

def sha(raw):return hashlib.sha256(raw).hexdigest()
records=[]
for signed in (False,True):
 for fault in ('stable','same_size_peer_swap_after_capture','mtime_touch_after_capture','append_after_capture','same_bytes_new_inode'):
  f=fx.ExcelPrepublicationTests();f.setUp()
  try:
   path=f.archive
   original=path.read_bytes();expected=sha(original)
   peer=path.with_name('peer.zip')
   replacement_reader=b'Z'*len(f.reader)
   with zipfile.ZipFile(path,'r') as z,zipfile.ZipFile(peer,'w') as target:
    for item in z.infolist():
     target.writestr(item,replacement_reader if item.filename=='FurusatoDocumentReader.exe' else z.read(item.filename))
   assert path.stat().st_size==peer.stat().st_size
   if fault=='same_bytes_new_inode':peer.write_bytes(original)
   expected_reader=replacement_reader if fault=='same_size_peer_swap_after_capture' else f.reader
   ci=dict(f.ci,accepted_workbook_sha256=sha(f.book_bytes),reader_sha256=sha(expected_reader))
   signature=dict(f.signature,archive_sha256=expected,reader_exe_sha256=sha(expected_reader)) if signed else None
   fired=[]
   real=m.ZipFile
   def hook(obj,*a,**kw):
    if not fired:
     fired.append(type(obj).__name__)
     if fault in ('same_size_peer_swap_after_capture','same_bytes_new_inode'):
      os.replace(peer,path)
     elif fault=='mtime_touch_after_capture':
      st=path.stat();os.utime(path,ns=(st.st_atime_ns,st.st_mtime_ns+3_000_000_000))
     elif fault=='append_after_capture':
      with path.open('ab') as out:out.write(b'synthetic trailing marker')
    return real(obj,*a,**kw)
   with patch.object(m,'ZipFile',side_effect=hook):
    try:result=m.verify(fx.HEAD,fx.RUN,fx.VERSION,path,expected,ci,f.manifest,signature);err=None
    except Exception as e:result=None;err=type(e).__name__+':'+str(e)
   if result:
    assert result['release_decision']=='HOLD'
   records.append(dict(signed=signed,fault=fault,first_zip_input=fired,returned=bool(result),error=err,
     receipt_archive=result.get('candidate_archive_sha256') if result else None,
     receipt_reader=result.get('candidate_reader_sha256') if result else None,
     expected=expected,physical_at_end_sha=sha(path.read_bytes()),expected_reader=sha(expected_reader)))
  finally:f.doCleanups()
print(json.dumps(records,indent=2))
