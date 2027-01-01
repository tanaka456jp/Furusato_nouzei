"""Static VBA plus local narrow state truth table only; NOT Windows/Excel/ACL tests."""
import hashlib,json
from pathlib import Path
p=Path(__file__).resolve().parent
d=p.parent/'furu-01-1055-shadow-a'
def hashblob(s):return hashlib.sha1(b'blob '+str(len(s)).encode()+b'\0'+s).hexdigest()
for lane in ('formal','minimal'):
 s=(d/f'{lane}.owner.bas').read_bytes()
 v=s.decode('utf-8-sig');base=(d/f'{lane}.bas').read_text(encoding='utf-8-sig')
 def sub(name):return v.split(name,1)[1].split('End Function',1)[0]
 claim=sub('Private Function ClaimBatchRecalcScratch')
 assert claim.index('MkDir proposed')<claim.index('ClaimBatchRecalcScratch = proposed')
 assert not any(x in claim for x in ('Resume Next','On Error','If fso.FolderExists','RmDir'))
 w=sub('Private Function WriteBatchEditorInputFile')
 assert w.index('Set file = fso.CreateTextFile(outputPath, False, False)')<w.index('createdInput = True')<w.index('If createdInput And Not fso Is Nothing Then')
 rec=sub('Public Function RecalculateBatchFromEditor(')
 lines=['scratch = ClaimBatchRecalcScratch(fso)','total = WriteBatchEditorInputFile(temporaryIn, submitted)','ownsInput = True','exitCode = RunBatchReaderWithAccessRetry','If exitCode <> 0 Or Not fso.FileExists(temporaryOut) Then','ownsOutput = True','RecalculateBatchFromEditor = LoadBoundBatchFromTsv','CleanUp:','If ownsInput Then','If ownsOutput Then','If Len(scratch) > 0 Then RmDir scratch']
 assert [rec.index(x) for x in lines]==sorted(rec.index(x) for x in lines)
 retry=v.split('Private Function RunBatchReaderWithAccessRetry',1)[1].split('End Function',1)[0]
 assert retry==base.split('Private Function RunBatchReaderWithAccessRetry',1)[1].split('End Function',1)[0]
 assert 'DeleteFolder' not in rec and 'Kill ' not in rec
 assert 'On Error Resume Next' in rec.split('CleanUp:',1)[1].split('Failed:',1)[0]
 print(lane,hashblob(s),': static order/claim-before-state/unchanged previous launch path/non-recursive cleanup checked; OS file ownership, privacy inheritance, outstanding leftovers NOT verified.')
