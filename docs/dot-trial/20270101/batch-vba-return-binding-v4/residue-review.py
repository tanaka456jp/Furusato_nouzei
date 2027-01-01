"""V4 source audit and finite Boolean control-flow model; no VBA/Excel execution."""
import hashlib,itertools,json
from pathlib import Path
D=Path(__file__).resolve().parent.parent/'furu-01-1055-shadow-a'
def h(b):return hashlib.sha1(b'blob '+str(len(b)).encode()+b'\x00'+b).hexdigest()
for lane in ('formal','minimal'):
 old=(D/(lane+'.owner.bas')).read_bytes();new=(D/(lane+'.residue.bas')).read_bytes()
 ov=old.decode('utf-8-sig');nv=new.decode('utf-8-sig')
 def rec(s):return s.split('Public Function RecalculateBatchFromEditor(',1)[1].split('End Function',1)[0]
 oc,nc=rec(ov),rec(nv)
 p='CleanUp:';f='Failed:'
 assert nc.split(p)[0].replace('    mBatchCleanupUnconfirmed = False\n','')==oc.split(p)[0]
 assert nc.split(f,1)[1]==oc.split(f,1)[1]
 old_cleanup,cleanup=oc.split(p,1)[1].split(f,1)[0],nc.split(p,1)[1].split(f,1)[0]
 assert cleanup.count('mBatchCleanupUnconfirmed = True')==3
 assert cleanup.count('Err.Number <> 0')==3
 assert cleanup.count('mBatchCleanupUnconfirmed = False')==0
 assert cleanup.count('Err.Clear')==4
 for required in ('If ownsInput Then','If ownsOutput Then','If Len(scratch) > 0 Then RmDir scratch','If mBatchCleanupUnconfirmed And Not quiet Then _','Exit Function'):
  assert required in cleanup
 for call in ('fso.DeleteFile temporaryIn, True','fso.DeleteFile temporaryOut, True','RmDir scratch'):
  assert cleanup.count(call)==old_cleanup.count(call)==1
  assert cleanup.index('If Err.Number <> 0 Then',cleanup.index(call))<cleanup.index('Err.Clear',cleanup.index(call))
 assert nv.count('Private mBatchCleanupUnconfirmed As Boolean')==1
 getter=nv.split('Public Function BatchCleanupUnconfirmedForTest() As Boolean',1)[1].split('End Function',1)[0].strip()
 assert getter=='BatchCleanupUnconfirmedForTest = mBatchCleanupUnconfirmed'
 # Existing result/stage/error/exit statements are unchanged by verified exact source comparison.
 counts={'quiet_or_good_no_popup':0,'warning_after_failure':0,'warning_after_success':0,'detected':0,'no_error_detected':0}
 for success,quiet,e1,e2,e3 in itertools.product((False,True),repeat=5):
  flag=e1 or e2 or e3
  warn=flag and not quiet
  counts['detected' if flag else 'no_error_detected']+=1
  counts[('warning_after_success' if success else 'warning_after_failure') if warn else 'quiet_or_good_no_popup']+=1
 print(json.dumps(dict(lane=lane,old=h(old),v4=h(new),source='static ordered diagnostic checks matched; no mutation, deletion, retry, formula, or result change',model=counts,native='NOT_RUN')))
