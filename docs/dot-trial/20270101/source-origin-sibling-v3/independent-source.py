"""Exact fixed candidate/source comparison; no VBA interpreter."""
from pathlib import Path
import re,hashlib,json
P=Path(__file__).resolve().parent

def sha(p):
 b=p.read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
oldp=P/'base/vba/TaxLawUpdater.bas';newp=P/'candidate/vba/TaxLawUpdater.bas'
fixtures=[P/'candidate/tools/test_vba_source_origin_binding.py',P/'candidate/tools/test_vba_source_origin_sibling_scope.py']
assert sha(oldp)=='1c495084c367cd4a8cc82c739e65d6a960ed45ab'
assert sha(newp)=='d4e719d5f87a7f5c429e4294d9b5494538934335'
assert sha(fixtures[0])=='55e7127f9b3a379b76256a3fa4f9a314dea760dc'
assert sha(fixtures[1])=='124a9e2c22711660d959830d89b257e970650150'
old,new=oldp.read_text(),newp.read_text()

def procs(s):return {m.group(1):m.group() for m in re.finditer(r'^(?:Private |Public )?(?:Sub|Function) (\w+)\b.*?^End (?:Sub|Function)',s,re.S|re.M)}
o,n=procs(old),procs(new)
assert set(n)-set(o)=={'CheckBatchEditorPage'} and not(set(o)-set(n))
changed=[k for k in o if o[k]!=n[k]]
assert changed==['CheckBatchSourcePopulation','CheckBatchEditorIdentity']
# Exact only-call difference in shared population; count, continuity and X
# validations remain verbatim, including all tail checks and formula vetoes.
assert o['CheckBatchSourcePopulation'].replace('CheckBatchEditorIdentity overview, editor, i + 5, i','CheckBatchEditorPage overview, editor, i + 5, i')==n['CheckBatchSourcePopulation']
identity=n['CheckBatchEditorIdentity'];page=n['CheckBatchEditorPage']
oldidentity=o['CheckBatchEditorIdentity']
# Both old page validations and strict target identity are exactly retained.
pagebody=page[page.index('    If page <'):page.index('End Sub')]
expected=oldidentity[oldidentity.index('    If page <'):oldidentity.index('    \' Names may')]
expected=expected.replace('If overview.Cells(row, 2).HasFormula Or editor.Cells(row, 2).HasFormula Or _\n       editor.Cells(row, 1).HasFormula Then _','If overview.Cells(row, 2).HasFormula Or editor.Cells(row, 2).HasFormula Then _').replace('原票番号・氏名に数式を使用できません。','原票番号に数式を使用できません。')
assert expected==pagebody
assert identity[identity.index('    \' Names may'):]==oldidentity[oldidentity.index('    \' Names may'):]
assert 'CheckBatchEditorPage overview, editor, row, page\n    If editor.Cells(row, 1).HasFormula Then _' in identity
# Exact input/output and selected-row functions have no changes, not merely
# textual lookalikes. Their gates precede file creation/worksheet mutation.
writer=o['WriteBatchEditorInputFile'];loader=o['LoadBatchFromTsv'];individual=o['LoadBatchPersonForSimulation'];lookup=o['BatchPersonRow']
assert writer.index('CheckBatchEditorIdentity summary, editor, index + 5, index')<writer.index('CreateTextFile(outputPath')
assert writer.index('CheckBatchSourcePopulation summary, editor, total')<writer.index('CreateTextFile(outputPath')
assert loader.index('CheckBatchEditorIdentity target, editor, index + 5, index')<loader.index('target.Unprotect')
assert loader.index('CheckBatchSourceSnapshot target,')<loader.index('target.Unprotect')
assert 'Err.Raise vbObjectError + 482, , "原票番号が重複しています。"' in lookup
assert 'CheckBatchEditorIdentity overview, sheet, found, page' in lookup
assert individual.index('r = BatchPersonRow(page)')<individual.index('CheckBatchSourcePopulation overview, editor, 0')<individual.index('BatchSourceMetadataForEdit(overview, r, raw(4), raw(5))')<individual.index('ResetSingleCaseInputs')
assert 'extra.Range("B20").Value2 = "REQUIRES_REVIEW"' in individual and 'extra.Range("B32").Value2 = Replace(raw(5), "|", ";")' in individual
assert 'CheckBatchSourceSnapshot overview, row, sourceFormat, warningText' in n['BatchSourceMetadataForEdit']
assert o['BatchSourceMetadataForEdit']==n['BatchSourceMetadataForEdit'] and o['CheckBatchSourceSnapshot']==n['CheckBatchSourceSnapshot']
# Verify not a single unparsed line outside functions changed. Replace the
# exact modified proc bodies in the old string to reconstruct the candidate.
rebuilt=old.replace(o['CheckBatchSourcePopulation'],n['CheckBatchSourcePopulation']).replace(o['CheckBatchEditorIdentity'],n['CheckBatchEditorPage']+'\n\n'+n['CheckBatchEditorIdentity'])
assert rebuilt==new
print(json.dumps({'old_sha':sha(oldp),'candidate_sha':sha(newp),'fixture_shas':[sha(p) for p in fixtures],'old_procedures':len(o),'changed':changed,'added':['CheckBatchEditorPage'],'all_other_source_bytes_preserved':True,'old_name_guard_retained':True,'whole_batch_validation_retained':True,'selected_row_metadata_guard_retained':True,'windows_vba':'NOT_RUN'},ensure_ascii=False,indent=2))
