from pathlib import Path
import itertools,re,json,hashlib
base=Path('3cf429b0.ps1').read_bytes()
candidate=Path('../furu-01-1135-parser-a/verify_excel.ps1').read_bytes()
# Build exact two replacements independently; preserve literal '$' and BOM/LF.
pairs=[('pdf','VBA PDF export'),('hiddenPdf','PDF export from home screen')]
replacements=[]
expect=base
for path,label in pairs:
 old=f"    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ExportDetailsToFile', ${path}))) $true '{label}'".encode('ascii')
 new=("\n".join((
 f"    $pdfDiagnostic = [string]($excel.Run('TaxLawUpdater.ExportDetailsDiagnosticForTest', ${path}))",
 r"    if ($pdfDiagnostic -notmatch '^(PASS|HOLD)\|[0-9]+\|-?[0-9]+$') { throw 'PDF_EXPORT_DIAGNOSTIC_INVALID' }",
 '    Write-Host "QA_PDF_EXPORT_DIAGNOSTIC $pdfDiagnostic"',
 f"    Assert-Value $pdfDiagnostic 'PASS|100|0' '{label}'"
 ))).encode('ascii')
 assert expect.count(old)==1
 expect=expect.replace(old,new)
 replacements.append((old,new))
assert candidate==expect
for old,new in reversed(replacements):candidate=candidate.replace(new,old)
assert candidate==base
pat=re.compile(r'^(PASS|HOLD)\|[0-9]+\|-?[0-9]+$',re.I)
cases=(
 itertools.product(('PASS','HOLD','pass','hold','FAIL','OK','SUCCESS',''),('100','0100','10','0','-100','+100','1e2','１００','100 ',' 100',''),('0','00','-0','-1','1','2147483647','-2147483648','+0','０','','0\n','0\r\n')) 
)
rs=[]
for parts in cases:
 x='|'.join(parts)
 shape=bool(pat.search(x));pass_exact=shape and x=='PASS|100|0'
 assert pass_exact == (x=='PASS|100|0')
 rs.append((x,shape,pass_exact))
for x in ('PASS|100|0;DELETE','PASS|100|0\nHOLD|100|0','PASS|100|0\x00','HOLD|100|0\nPASS|100|0','PASS|100|0|0',' PASS|100|0','PASS|100|0 '):
 shape=bool(pat.search(x));pass_exact=shape and x=='PASS|100|0'
 assert not pass_exact
 rs.append((x,shape,pass_exact))
result={'old_bytes':len(base),'new_bytes':len(expect),'old_bom':base[:3].hex(),'new_bom':expect[:3].hex(),'exact_two_replacements':True,'inverse_restores_old_bytes':True,'cases':len(rs),'shape_valid':sum(x[1] for x in rs),'success':sum(x[2] for x in rs),'rows':rs}
Path('review_result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print({k:v for k,v in result.items() if k!='rows'})
