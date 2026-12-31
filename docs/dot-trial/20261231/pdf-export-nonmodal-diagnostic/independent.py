"""Offline static C review of the candidate. No PS/COM, tests, workflow or production data."""
from pathlib import Path
import hashlib, re, datetime as dt, json, sys
d=Path(__file__).resolve().parent
a=d.parent/'furu-31-1135-pdf-a'
spec=[("formal","verify_excel.ps1","TaxLawUpdater.bas","45ad4735a4e19cb2811540ecccf5502c4c8216c6","0340ce9457646b3a87b211a278151e48a0611b97","9a7558be2a70034c950aac1d76a81225e9ed7c5d"),
      ("dedicated","../furu-31-1135-pdf-a/dedicated.ps1","dedicated.bas","519cb9ecde6d5e1d95ec54c1c4bbc97a129ddcf6","0bed0846a8eec155e3b107ef5e5f6ec195b9ec36","9a0d037ef07ec32a19e5f74155cc047e5e91bd18")]
def gitblob(contents): return hashlib.sha1(b"blob "+str(len(contents)).encode()+b"\0"+contents).hexdigest()
out=[]
for tag,base_name,vba_name,base_pin,sha,vba_pin in spec:
    old=(d/base_name).read_bytes()
    vb=(d/vba_name).read_bytes()
    new=(a/tag/'tools/verify_excel.ps1').read_bytes()
    assert (gitblob(old),gitblob(new),gitblob(vb))==(base_pin,sha,vba_pin)
    s=new.decode("utf-8")
    p=s.index("# Run the existing VBA adapter ")
    e=s.index("function Assert-PrintConfiguration",p)
    helper=s[p:e]
    q=s[:p]+s[e:]
    for slot,lab in [("$pdf","VBA PDF export"),("$hiddenPdf","PDF export from home screen")]:
        changed=f"Assert-OwnedPdfExport $excel $book $copy {slot}\n"
        original=f"Assert-Value ([bool]($excel.Run('TaxLawUpdater.ExportDetailsToFile', {slot}))) $true '{lab}'\n"
        assert q.count(changed)==1
        q=q.replace(changed,original)
    assert q.encode("utf-8")==old, "any other production/test/guard change is outside scope"
    assert helper.count("$app.Run(")==1
    assert helper.index("OrdinalIgnoreCase")<helper.index("$app.Run(")
    assert helper.index("$receipt -isnot [string]")<helper.index("'PASS|100|0', [StringComparison]::Ordinal")
    assert helper.count("return }")==1 and "catch" not in helper and "finally" not in helper
    assert "throw 'QA_PDF_INVALID_RECEIPT'" in helper
    assert not re.search(r'(?im)^\s*(?:Start-Process|Stop-Process|Get-Process|Set-ItemProperty|Invoke-|Start-Sleep)|\$app\.(?:DisplayAlerts|Visible|EnableEvents|AutomationSecurity|Interactive)\s*=', helper)
    src=vb.decode("utf-8")
    wrapper=re.search(r'Public Function ExportDetailsDiagnosticForTest\([^\n]*\n([\s\S]+?)End Function',src).group(1)
    prod=re.search(r'Public Function ExportDetailsToFile\([^\n]*\n([\s\S]+?)End Function',src).group(1)
    assert wrapper.count("If ExportDetailsToFile(destination) Then")==1 and wrapper.count('"PASS|100|0"')==1
    assert prod.index("CheckReportAvailable screen")<prod.index("ExportAsFixedFormat")<prod.index("If fso.GetFile(temporary).Size < 500")<prod.index("fso.MoveFile temporary, destination")<prod.index('ExportDetailsToFile = True')
    assert "If fso.FileExists(destination)" in prod and "Err.Raise vbObjectError + 113" in prod
    assert s.index("Assert-OwnedPdfExport $excel $book $copy $pdf\n") < s.index("'PDF header'") < s.index("'PDF not modified on refusal'") < s.index("Assert-OwnedPdfExport $excel $book $copy $hiddenPdf\n") < s.index("'Details returned to hidden after home-screen PDF export'")
    out.append({'scope':tag,'base':base_pin,'harness':sha,'unchanged_vba':vba_pin,'verdict':'STATIC_CHANGE_BOUNDARY_MATCH'})
log=(d/'public-stage-excerpt.log').read_text().splitlines()
starts=[l for l in log if re.search(r'QA_STAGE [\d:]+ pdf-export-first-start$',l)]
ends=[l for l in log if "QA_FAIL_AT_STAGE pdf-export-first-start:" in l]
assert len(starts)==len(ends)==1
elapsed=(dt.datetime.fromisoformat(ends[0].split()[0].replace('Z','+00:00'))-dt.datetime.fromisoformat(starts[0].split()[0].replace('Z','+00:00'))).total_seconds()
assert elapsed>41800 and "0x800A9C68" in ends[0]
assert not any('pdf-export-first-done' in l for l in log) and any('verify_excel.ps1:2753' in l for l in log)
print(json.dumps({'results':out,'run':52764198983,'job':163313914449,'seconds_to_COM_error':elapsed,
'actual_modal_or_driver_cause':'NOT_ESTABLISHED','PowerShell_5_1_Excel_COM':'NOT_RUN','new_Excel_Acceptance':'NOT_RUN','release':'HOLD'},indent=2))
