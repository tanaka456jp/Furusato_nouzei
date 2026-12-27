"""Independent synthetic actual filesystem publication tests; no real PDF/customer data or PC."""
import csv,json,sys,os,tempfile,threading,stat
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'furu-27-1335-b'/'candidate'/'tools'))
import batch_manual_edit as edit
import bulk_salary_only as bulk
def make_input(path,i):
 row={'year':2026,'format':'PDF_TEXT','warnings':[],'municipality_hint':{'class':'STANDARD'},'fields':{'salary_gross':7000000,'salary_reference':5200000,'social_insurance':i,'income_tax_withheld':284300}}
 with path.open('x',encoding='ascii',newline='') as stream:
  wr=csv.DictWriter(stream,fieldnames=edit.INPUT_COLUMNS,delimiter='\t',lineterminator='\n');wr.writeheader();wr.writerow(dict(PAGE=1,RECIPIENT_NAME_HEX='',**bulk.pack_editor_source(row,2026)))
def import_normal(dest):
 bulk.write_batch_bridge([{'PAGE':1,'STATUS':'HOLD','REASON':'PAGE_READ_ERROR'}],dest)
def status(f):
 try:return ['SUCCESS',f()]
 except Exception as exc:return [type(exc).__name__,str(exc)]
def no_temp(root):return not list(root.glob('.furusato_batch_*'))
with tempfile.TemporaryDirectory() as d:
 root=Path(d);a=root/'a';b=root/'b';dest=root/'out';make_input(a,900000);make_input(b,1100000);originals={a:a.read_bytes(),b:b.read_bytes()};ea=root/'expected_edit';ei=root/'expected_import';edit.recalculate_file(a,ea);import_normal(ei);expected=ea.read_bytes(),ei.read_bytes();assert expected[0]!=expected[1]
 out={}
 for first in ('edit','import'):
  # Force actual complete fsync of both stage files, then the selected complete publication order.
  two=threading.Barrier(2,timeout=5);released=threading.Event();role=threading.local();native_fsync=os.fsync
  def sync(fd):
   native_fsync(fd);two.wait()
   if role.name!=first and not released.wait(5):raise RuntimeError('timed out')
  def task(r):
   role.name=r
   try:return status(lambda:edit.recalculate_file(a,dest) if r=='edit' else import_normal(dest))
   finally:
    if r==first:released.set()
  with patch.object(os,'fsync',side_effect=sync),ThreadPoolExecutor(2) as pool:
   out[first]=dict(zip(('edit','import'),pool.map(task,['edit','import'])))
  out[first]['winner']='EDIT' if dest.read_bytes()==expected[0] else 'IMPORT' if dest.read_bytes()==expected[1] else 'OTHER'
  out[first]['no_staging_files']=no_temp(root)
  dest.unlink()
 assert out['edit']['edit']==['SUCCESS',1] and out['edit']['import'][0]=='SUCCESS' and out['edit']['winner']=='IMPORT'
 assert out['import']['edit']==['ValueError','EDIT_FILES_INVALID'] and out['import']['import'][0]=='SUCCESS' and out['import']['winner']=='IMPORT'
 ea2=root/'expected_edit2';edit.recalculate_file(b,ea2);expected2=ea2.read_bytes();assert expected2!=expected[0]
 for first in ('a','b'):
  two=threading.Barrier(2,timeout=5);released=threading.Event();role=threading.local();native_fsync=os.fsync
  def sync_edit(fd):
   native_fsync(fd);two.wait()
   if role.name!=first and not released.wait(5):raise RuntimeError('timed out')
  def run_edit(r):
   role.name=r
   try:return status(lambda:edit.recalculate_file(a if r=='a' else b,dest))
   finally:
    if r==first:released.set()
  with patch.object(os,'fsync',side_effect=sync_edit),ThreadPoolExecutor(2) as pool:
   outcomes=dict(zip(('a','b'),pool.map(run_edit,['a','b'])))
  loser='b' if first=='a' else 'a'
  assert outcomes[first]==['SUCCESS',1] and outcomes[loser]==['ValueError','EDIT_FILES_INVALID']
  assert dest.read_bytes()==(expected[0] if first=='a' else expected2) and no_temp(root)
  out['two_edit_writers_first_'+first]=outcomes
  dest.unlink()
 # New symlink and stale target must not be treated as empty path. POSIX link refuses EEXIST.
 outside=root/'nonexistent';dest.symlink_to(outside)
 out['dangling_output_symlink']=status(lambda:edit.recalculate_file(a,dest))
 assert dest.is_symlink() and not outside.exists()
 dest.unlink()
 # Late concurrent entry with different spelling role: hard link-existing source protected.
 dest.hardlink_to(a);before=a.read_bytes();out['source_hardlink_as_output']=status(lambda:edit.recalculate_file(a,dest));assert a.read_bytes()==before;dest.unlink()
 # Simulate an independently established cleanup failure AFTER successful publication, not a filesystem escape.
 unlink=Path.unlink
 def reject_unlink(self,*args,**kw):
  if self.name.startswith('.furusato_batch_'):raise PermissionError('simulated staging removal denial')
  return unlink(self,*args,**kw)
 with patch.object(Path,'unlink',reject_unlink):
  out['known_cleanup_error_after_successful_link']=status(lambda:edit.recalculate_file(a,dest))
 assert dest.read_bytes()==expected[0]
 stages=list(root.glob('.furusato_batch_*'));assert len(stages)==1 and stages[0].samefile(dest)
 out['known_cleanup_error_after_successful_link_destination_present']=True
 out['mode_after_publication']=oct(stat.S_IMODE(dest.stat().st_mode))
 for p in stages:p.unlink()
 dest.unlink()
 assert all(p.read_bytes()==value for p,value in originals.items())
 out['source_files_unchanged']=True
 print(json.dumps({'scope':'actual POSIX filesystem create-only edit vs ordinary import; mixed ordering forced using actual fsync, no native Windows; mocked staging cleanup denial only', 'evidence':out},indent=2))
