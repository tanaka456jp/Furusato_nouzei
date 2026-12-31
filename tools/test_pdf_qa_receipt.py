"""Linux source contracts only. Does not run Excel, PowerShell or the printer."""
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]

def section(s, a, b):
    assert s.count(a) == 1, a
    return s.split(a, 1)[1].split(b, 1)[0]

def ordered(test, s, *parts):
    for part in parts:
        test.assertIn(part, s)
        s = s.split(part, 1)[1]

class PdfResultContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ps = (ROOT/'tools/verify_excel.ps1').read_text(encoding='utf-8-sig')
        cls.vba = (ROOT/'vba/TaxLawUpdater.bas').read_text(encoding='utf-8-sig')
        cls.h = section(cls.ps, 'function Assert-OwnedPdfExport(', '\n}')
        cls.adapter = section(cls.vba, 'Public Function ExportDetailsDiagnosticForTest(', 'End Function')

    def test_owned_copy_before_app_run(self):
        ordered(self, self.h, '[string]::Equals([string]$targetBook.FullName, $ownedCopy, [StringComparison]::OrdinalIgnoreCase)', "throw 'QA_PDF_WORKBOOK_MISMATCH'", '$targetBook.Name).Replace(', "'!TaxLawUpdater.ExportDetailsDiagnosticForTest", '$receipt = $app.Run($macro, $destination)')
        self.assertNotIn('ActiveWorkbook', self.h)
        self.assertEqual(self.h.count('.Run('), 1)
        self.assertNotRegex(self.h.lower(), r'\b(try|catch|while|foreach|do|until|sleep|start-process|stop-process|invoke-expression|retry|kill)\b')

    def test_single_real_export_no_substitute(self):
        ordered(self, self.adapter, 'On Error GoTo Failed', 'mPdfExportStage = 0',
            'If ExportDetailsToFile(destination) Then', '"PASS|100|0"', 'Else',
            '"HOLD|" & CStr(mPdfExportStage) & "|0"', 'Exit Function',
            'Failed:', '"HOLD|" & CStr(mPdfExportStage) & "|" & CStr(Err.Number)')
        self.assertEqual(self.adapter.count('ExportDetailsToFile('), 1)
        self.assertNotRegex(self.adapter, 'On Error Resume Next|MsgBox|InputBox|ExportAsFixedFormat|PrintOut')

    def test_pass_is_exact_ordinal_and_only_success_return(self):
        ordered(self, self.h, '$receipt -isnot [string]', "throw 'QA_PDF_INVALID_RECEIPT'",
                "[string]::Equals($receipt, 'PASS|100|0', [StringComparison]::Ordinal)", '{ return }',
                '$receipt -cmatch ', "throw ('QA_PDF_STAGE_ERROR ' + $receipt)", "throw 'QA_PDF_INVALID_RECEIPT'")
        self.assertEqual(self.h.count('return'), 1)
        self.assertNotIn('[bool]', self.h)
        # This is a model of the explicit string comparison, not VM execution.
        values=(None, 0, 1, True, False, b'PASS|100|0', ['PASS|100|0'], '',
                'PASS', 'PASS|90|0', 'PASS|100|1', 'pass|100|0', 'PASS|100|0 ',
                ' PASS|100|0', 'PASS|100|0\n', 'PASS|100|０', 'PASS|100|0\0', 'HOLD|100|0')
        self.assertFalse(any(type(x) is str and x=='PASS|100|0' for x in values))

    def test_failure_text_is_only_allowed_stage_and_digits(self):
        raw = re.search(r"\$receipt -cmatch '([^']+)'", self.h).group(1)
        self.assertTrue(raw.startswith(r'\A') and raw.endswith(r'\z'))
        rx = re.compile(raw[:-2]+r'\Z')
        for n in range(0, 101, 10):
            for err in (0, 1, -1, 123, -2147221399, 2147483647):
                self.assertIsNotNone(rx.fullmatch(f'HOLD|{n}|{err}'))
        for s in ('HOLD|1|0','HOLD|0|','HOLD|50|+1','HOLD|20|01','hold|60|1',
                  'HOLD|50|1\n','HOLD|10|１２','HOLD|100|12345678901',
                  'HOLD|60|secret','HOLD|60|1|EXTRA','HOLD|60|0\x00'):
            self.assertIsNone(rx.fullmatch(s))

    def test_both_real_positive_calls_and_postconditions(self):
        self.assertEqual(self.ps.count('    Assert-OwnedPdfExport $excel $book $copy '), 2)
        ordered(self, self.ps, "QA-Stage 'show-details-done'", "Assert-Value $detail.Visible -1",
            "QA-Stage 'pdf-export-first-start'", 'Assert-OwnedPdfExport $excel $book $copy $pdf\n',
            "QA-Stage 'pdf-export-first-done'", "if ((Get-Item -LiteralPath $pdf).Length -lt 500)",
            "Assert-Value $pdfSignature '%PDF-' 'PDF header'", "'User remains on detail screen after PDF export'",
            'Get-FileHash -Algorithm SHA256 -LiteralPath $pdf', "TryExportDetailsToFileForTest', $pdf",
            "if (-not $mustRejectPdfOverwrite)", "'PDF not modified on refusal'",
            "Assert-Value $detail.Visible 2", "QA-Stage 'pdf-export-hidden-start'",
            'Assert-OwnedPdfExport $excel $book $copy $hiddenPdf\n', "QA-Stage 'pdf-export-hidden-done'",
            "'Details returned to hidden after home-screen PDF export'", "'_furusato_pdf_*.pdf'")

    def test_stale_negative_cases_preserved(self):
        ordered(self, self.ps, "TryExportDetailsToFileForTest'), $blockedPdf",
            "Test-Path -LiteralPath $blockedPdf", "TryExportDetailsToFileForTest'), $blockedRelativePdf",
            "Test-Path -LiteralPath $blockedRelativePdf", "QA-Stage 'pdf-export-first-start'")

    def test_product_uses_real_guard_and_no_overwrite_publication(self):
        p = section(self.vba,'Public Function ExportDetailsToFile(', 'End Function')
        ordered(self, p, 'mPdfExportStage = 10', 'Application.Calculate',
            'RevealVerifiedResults', 'CheckReportAvailable screen', 'fso.FileExists(destination)',
            'mPdfExportStage = 50', 'ExportAsFixedFormat', 'mPdfExportStage = 80',
            'If Not fso.FileExists(temporary)', 'If fso.GetFile(temporary).Size < 500',
            'fso.MoveFile temporary, destination', 'mPdfExportStage = 100',
            'ExportDetailsToFile = True', 'Failed:', 'Err.Raise code')
        self.assertEqual(p.count('.ExportAsFixedFormat'),2)
        self.assertNotRegex(p,'DisplayAlerts =|MsgBox|InputBox')

if __name__=='__main__':
    unittest.main()
