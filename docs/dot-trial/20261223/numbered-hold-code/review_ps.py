from pathlib import Path
from hashlib import sha1,sha256
import re,json
root=Path('../furu-next-20261223-1157')
def read(k):
 d=(root/k/'tools/verify_excel.ps1').read_bytes()
 return d.decode('utf-8-sig'),sha1(f'blob {len(d)}\0'.encode()+d).hexdigest()
old,oldid=read('base');new,newid=read('candidate')
a=new.index('    # Approved numeric reason codes');b=new.index('    # Client case files',a)
extra=new[a:b];assert new[:a]+new[b:]==old
fields=re.findall("'([A-Z_0-9]+)'",extra.split('$fieldReasons = @(',1)[1].split(')',1)[0])
labels=re.findall("'([^']+)'",extra.split('$fieldLabels = @(',1)[1].split(')',1)[0])
assert fields==['PDF_G26_INCLUDED_REVIEW','PDF_G46_AMOUNT_REVIEW','PDF_G47_AMOUNT_REVIEW','UNDER16_REVIEW_REQUIRED']
v=(root/'candidate/vba/TaxLawUpdater.bas').read_text(encoding='utf-8-sig')
for f,label in zip(fields,labels,strict=True):
 assert label in re.search(r'Case "'+f+'"\s+BatchReasonLabel = "([^"]+)"',v)[1]
assert "$fieldPath = Join-Path $dir 'synthetic-field-number-holds.tsv'" in extra
assert extra.count('[IO.File]::WriteAllLines($fieldPath,')==2 and extra.count('[Text.Encoding]::ASCII')==2
assert re.findall(r"\$excel.Run\('([^']+)'",extra)==['TaxLawUpdater.TryLoadBatchFromTsvForTest']*2
assert not re.search(r'(?im)Start-Process|Invoke-|New-Object|Open\(|Remove-Item|Set-Item|Remove-Item|Invoke-WebRequest|Get-Credential',extra)
assert "('FurusatoQA_' + [Guid]::NewGuid().ToString('N'))" in old and 'Remove-Item -LiteralPath $dir -Recurse -Force' in old
assert '@($fieldLines)' in extra and '@($batchLines)' in extra
assert 'BATCH_NUMERIC_REASON_SCOPE_EXPANDED' in extra and 'BATCH_FIELD_HOLD_ROLLBACK_LOST' in extra
assert "if (-not [bool]($excel.Run" in extra and "if ([bool]($excel.Run" in extra
res={'base_sha':oldid,'candidate_sha':newid,'delta_added_lines':len(extra.splitlines()),'exact_old_script_if_block_removed':True,'fixed_normal_plus_four_known_holds':True,'unknown_and_nonhold_negative_with_rollback_assertions':True,'all_four_expected_display_fragments_match_vba':True,'new_paths':'one ASCII synthetic TSV under existing unique temporary QA directory; existing finally cleanup unchanged','checks_scope':'static source only; no Windows PowerShell/Excel/VBA or real data, no new process, no privilege changes, existing source only policy unchanged'}
Path('PS_STATIC.json').write_text(json.dumps(res,indent=2)+'\n');print(res)
