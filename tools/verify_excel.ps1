#Requires -Version 5.1
# Run on a dedicated Windows Excel desktop with VBOM access configured for the build user.
param(
    [Parameter(Mandatory=$true)][string]$Workbook,
    [string]$ReaderExecutable = '',
    [switch]$BatchBridgeOnly,
    [switch]$FullSyntheticSuite,
    [string]$SourceOnlyEvidencePath = '',
    [string]$EvidencePath = '',
    [string]$PdfEvidencePath = '',
    [ValidatePattern('^[a-f0-9]{40}$')][string]$SourceHead
)
$ErrorActionPreference = 'Stop'
# An isolated source-only check must never produce a full Excel acceptance
# certificate: the unsigned reader EXE is still blocked by Windows.
if ($BatchBridgeOnly -and ($EvidencePath -or $PdfEvidencePath -or $ReaderExecutable)) {
    throw 'BATCH_SOURCE_ONLY_CANNOT_APPROVE_RELEASE'
}
if ($FullSyntheticSuite -and -not $BatchBridgeOnly) {
    throw 'FULL_SYNTHETIC_SUITE_REQUIRES_SOURCE_ONLY_MODE'
}
if ($SourceOnlyEvidencePath) {
    if (-not ($BatchBridgeOnly -and $FullSyntheticSuite) -or
        -not $SourceHead -or
        (Test-Path -LiteralPath $SourceOnlyEvidencePath) -or
        -not (Test-Path -LiteralPath (Split-Path -Parent $SourceOnlyEvidencePath) -PathType Container)) {
        throw 'SOURCE_ONLY_EVIDENCE_REQUIRES_ISOLATED_FULL_SUITE'
    }
}
$Workbook = (Resolve-Path -LiteralPath $Workbook).Path
$dir = Join-Path ([System.IO.Path]::GetTempPath()) ('FurusatoQA_' + [Guid]::NewGuid().ToString('N'))
[void][IO.Directory]::CreateDirectory($dir)
$copy = Join-Path $dir 'FurusatoQA.xlsm'
[IO.File]::Copy($Workbook, $copy)
$excel = $null; $book = $null; $savedCase = $null; $homeSheet = $null; $settings = $null; $checks = $null; $detail = $null
$passed = $false
$splitCases = @()
$failureSummary = ''
$lastVbaUpdateStage = ''
$excelVersion = ''
$sourceSha256 = (Get-FileHash -LiteralPath $Workbook -Algorithm SHA256).Hash
$startedUtc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
function Assert-Value($actual, $expected, [string]$label) {
    if ($actual -cne $expected) { throw "$label expected [$expected], got [$actual]" }
}
# Synthetic independent expectations: salary income 5.2m, 2026 basic 670k,
# resident basic 430k, housing possible 300k, ordinary 2024 occupancy.
function Assert-EditedHousingScenario($overview, $editor, [long]$deductions, [long]$oneStop, [long]$filing, [string]$label) {
    Assert-Value $overview.Range('F6').Value2 $deductions "$label national deductions"
    Assert-Value $overview.Range('J6').Value2 '参考額（仮）' "$label provisional status"
    Assert-Value $overview.Range('I6').Value2 $oneStop "$label one-stop reference"
    Assert-Value $overview.Range('T6').Value2 $filing "$label tax-return reference"
    Assert-Value $overview.Range('G6').Value2 0 "$label original withholding"
    Assert-Value $editor.Range('J6').Value2 0 "$label editor original withholding"
    Assert-Value $editor.Range('Z6').Value2 278500 "$label original housing applied"
    Assert-Value $editor.Range('AA6').Value2 300000 "$label housing possible"
    if ([string]$overview.Range('K6').Value2 -notlike '*手修正欄による試算*住宅控除の所得税・住民税配分を再計算*') {
        throw "$label scenario warning missing"
    }
    Assert-Value $overview.Range('B7').Value2 2 "$label second page"
    Assert-Value $overview.Range('G7').Value2 284300 "$label second source withholding"
}
function Assert-EditedHousingHold($overview, [string]$label) {
    Assert-Value $overview.Range('J6').Value2 'HOLD／要確認' "$label unsupported claim HOLD"
    Assert-Value ([string]$overview.Range('I6').Value2) '' "$label masks one-stop"
    Assert-Value ([string]$overview.Range('T6').Value2) '' "$label masks filing"
    Assert-Value $overview.Range('B7').Value2 2 "$label second person retained"
    Assert-Value $overview.Range('J7').Value2 '参考額（仮）' "$label second person unaffected"
}
function Assert-PrintConfiguration($sheet, [string]$label, [string]$rangePattern) {
    $page = $sheet.PageSetup
    $area = [string]$page.PrintArea
    if ($area -notmatch $rangePattern) {
        throw "$label print area is unexpected"
    }
    Assert-Value ([int]$page.PaperSize) 9 "$label A4 paper"
    Assert-Value ([int]$page.Orientation) 1 "$label portrait orientation"
    Assert-Value ([int]$page.FitToPagesWide) 1 "$label fit to one page wide"
    Assert-Value ([int]$page.FitToPagesTall) 1 "$label fit to one page tall"
    Assert-Value ([bool]$page.CenterHorizontally) $true "$label print centered"
}
function Assert-MacroAction([string]$actual, [string]$expected, [string]$label) {
    # Excel may normalize OnAction by removing quotes around an ASCII
    # workbook name. Ownership is validated after lexical normalization.
    $normalized = $actual
    if ($actual -match "^'([^']+)'!(.+)$") {
        $normalized = $Matches[1] + '!' + $Matches[2]
    }
    Assert-Value $normalized $expected $label
}
$script:qaStage = 'initializing'
function QA-Stage([string]$stage) {
    $script:qaStage = $stage
    Write-Host ('QA_STAGE ' + [DateTime]::UtcNow.ToString('HH:mm:ss') + ' ' + $stage)
}
QA-Stage 'start'
try {
    QA-Stage 'excel-com-create'
    $excel = New-Object -ComObject Excel.Application
    $excelVersion = [string]$excel.Version
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.AskToUpdateLinks = $false
    # This process opens only the fresh, locally built test copy.
    $excel.AutomationSecurity = 1
    QA-Stage 'qa-workbook-open-start'
    $book = $excel.Workbooks.Open($copy, 0, $false)
    QA-Stage 'qa-workbook-open-done'
    $excel.AutomationSecurity = 3
    $homeSheet = $book.Worksheets.Item('操作画面')
    $settings = $book.Worksheets.Item('設定・税率')
    $checks = $book.Worksheets.Item('自動回帰テスト')
    $detail = $book.Worksheets.Item('計算根拠')
    QA-Stage 'worksheet-handles-acquired'
    # This is a renamed test COPY, so bind its buttons to the test workbook.
    $excel.Run('TaxLawUpdater.BindButtons')
    Assert-MacroAction ([string]$homeSheet.Buttons().Item('btnTaxLawUpdate').OnAction) 'FurusatoQA.xlsm!TaxLawUpdater.TaxLawUpdate' 'Main case macro ownership'
    $splitLink = $homeSheet.Range('A2')
    Assert-Value $splitLink.Hyperlinks.Count 1 'Split settings link available at A2'
    Assert-Value ([string]$splitLink.Hyperlinks.Item(1).SubAddress) "'操作画面'!A95" 'Four-mode menu link target'
    foreach ($route in @(@{Cell='A97'; Target='A10'}, @{Cell='A101'; Target='A42'}, @{Cell='A105'; Target='A1'})) {
        $routeCell = $homeSheet.Range($route.Cell)
        Assert-Value $routeCell.Hyperlinks.Count 1 ("Menu link count " + $route.Cell)
        Assert-Value ([string]$routeCell.Hyperlinks.Item(1).SubAddress) ("'操作画面'!" + $route.Target) ("Menu link target " + $route.Cell)
    }
    foreach ($disabledCell in @('A99','A103')) {
        Assert-Value $homeSheet.Range($disabledCell).Hyperlinks.Count 0 ("Unavailable mode must not link " + $disabledCell)
    }
    $linkBottom = [double]$splitLink.Top + [double]$splitLink.Height
    $controls = $homeSheet.Buttons()
    for ($i=1; $i -le $controls.Count; $i++) {
        $control = $controls.Item($i)
        if ([double]$control.Top -lt $linkBottom -and ([double]$control.Top + [double]$control.Height) -gt [double]$splitLink.Top) {
            throw 'Installed form control obscures the split settings link'
        }
    }
    QA-Stage 'split-settings-link-unobstructed'
    # D33 must be operable, not hidden under the row-7 command buttons.
    # This was found through actual synthetic PC① screenshots.
    $projectionInput = $homeSheet.Range('D33')
    Assert-Value ([string]$homeSheet.Range('C33').Value2) '翌年試算の前提確認' 'Visible projection review label'
    Assert-Value ([string]$projectionInput.Value2) '未確認' 'Projection review defaults to unconfirmed'
    Assert-Value ([string]$homeSheet.Range('D34').Value2) '同一年分' 'Year relation displayed beside projection review'
    $projectionControls = $homeSheet.Buttons()
    for($projectionIndex=1; $projectionIndex -le $projectionControls.Count; $projectionIndex++) {
        $ctl = $projectionControls.Item($projectionIndex)
        if ([double]$ctl.Left -lt ([double]$projectionInput.Left + [double]$projectionInput.Width) -and
            ([double]$ctl.Left + [double]$ctl.Width) -gt [double]$projectionInput.Left -and
            [double]$ctl.Top -lt ([double]$projectionInput.Top + [double]$projectionInput.Height) -and
            ([double]$ctl.Top + [double]$ctl.Height) -gt [double]$projectionInput.Top) {
            throw 'Projection review D33 is obscured by a form control'
        }
    }
    QA-Stage 'projection-review-visible-unobstructed'
    QA-Stage 'initial-recalculate-start'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'initial-recalculate-done'
    Assert-Value $checks.Range('B47').Value2 52 'Regression cases'
    Assert-Value $checks.Range('B49').Value2 'PASS' 'Regression verdict'
    Assert-Value $homeSheet.Range('B8').Value2 '' 'Blank input hides limit'
    Assert-Value ([string]$homeSheet.Range('B28').Value2) '入力待ち：支払金額・源泉徴収税額・社会保険料等を入力してください' 'Fresh form neutral waiting state'
    Assert-Value ([string]$homeSheet.Range('A9').Value2) '入力待ち：支払金額・源泉徴収税額・社会保険料等を入力してください' 'Visible guidance instead of red error'
    Assert-Value $detail.Visible 2 'Calculation details start hidden'
    foreach ($controlName in @('btnReturnHome','btnPrintDetails','btnExportDetails')) {
        $detailButton = $detail.Buttons().Item($controlName)
        if ($detailButton.Top -lt $detail.Range('A4').Top -or
            ($detailButton.Top + $detailButton.Height) -gt $detail.Range('A5').Top) {
            throw 'DETAIL_BUTTON_OVERLAPS_CALCULATION_ROWS'
        }
        if ([bool]$detailButton.PrintObject) { throw 'DETAIL_BUTTON_VISIBLE_IN_PDF' }
    }
    QA-Stage 'detail-layout-controls-separated-pass'
    QA-Stage 'initial-regressions-pass'
    # Bulk mode is independent from single-case inputs.  Exercise the real
    # VBA TSV loader with fabricated five-person rows, not private PDFs.
    QA-Stage 'batch-salary-only-five-list-start'
    $batchHead = @('PAGE','YEAR','SALARY_GROSS','SALARY_INCOME',
                   'TOTAL_DEDUCTIONS','SOURCE_TAX','SOCIAL_INSURANCE',
                   'REFERENCE_LIMIT','STATUS','REASON') -join "`t"
    $batchLines = @($batchHead)
    for ($person=1; $person -le 5; $person++) {
        $limit = if ($person -eq 1) { '55000' } else { '' }
        $verdict = if ($person -eq 1) { 'PROVISIONAL' } else { 'HOLD' }
        $reason = if ($person -eq 1) { 'SALARY_ONLY_HYPOTHESIS' } else {
            'COMPLEX_DEDUCTIONS_SINGLE_ONLY'
        }
        $batchLines += (@($person,2025,(5000000 + $person*100000),
                         3560000,1680000,95900,1000000,$limit,
                         $verdict,$reason) -join "`t")
    }
    $batchPath = Join-Path $dir 'synthetic-five-batch.tsv'
    [IO.File]::WriteAllLines($batchPath, [string[]]$batchLines,
                              [Text.Encoding]::ASCII)
    # Never call a potentially throwing VBA loader directly from unattended
    # Excel COM: an unhandled VBA runtime-error dialog blocks the runner.
    QA-Stage 'batch-v1-loader-call-start'
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest', $batchPath))) {
        $code = [long]($excel.Run('TaxLawUpdater.BatchLastInnerErrorForTest'))
        throw ('BATCH_V1_LOAD_REJECTED_CODE=' + $code)
    }
    QA-Stage 'batch-v1-loader-call-pass'
    $batchSheet = $book.Worksheets.Item('一括計算一覧')
    Assert-Value $batchSheet.Range('B6').Value2 1 'First selected PDF page'
    Assert-Value $batchSheet.Range('B10').Value2 5 'Fifth selected PDF page'
    Assert-Value $batchSheet.Range('D6').Value2 5100000 'First source remains separate'
    Assert-Value $batchSheet.Range('D10').Value2 5500000 'Fifth source remains separate'
    Assert-Value $batchSheet.Range('I6').Value2 55000 'Provisional first row'
    Assert-Value ([string]$batchSheet.Range('I7').Value2) '' 'HOLD has no reference limit'
    Assert-Value ([string]$batchSheet.Range('J7').Value2) 'HOLD／要確認' 'HOLD status visible'
    Assert-Value ([string]$homeSheet.Range('B12').Value2) '' 'Bulk leaves single-case salary unchanged'
    Assert-Value ([string]$homeSheet.Range('B15').Value2) '' 'Bulk leaves single-case withholding unchanged'
    Assert-Value ([string]$homeSheet.Range('B16').Value2) '' 'Bulk leaves single-case social insurance unchanged'
    # An unsafe HOLD row with a nonblank reference must fail without
    # destroying the previously generated five-page list.
    $invalidLines = @($batchLines)
    $invalidLines[2] = $invalidLines[2].Replace("`t`tHOLD`t", "`t12345`tHOLD`t")
    $invalidPath = Join-Path $dir 'synthetic-batch-invalid.tsv'
    [IO.File]::WriteAllLines($invalidPath, [string[]]$invalidLines,
                              [Text.Encoding]::ASCII)
    # Never call the throwing loader directly from Excel COM for a
    # deliberately malformed file: it may display a modal VBA error dialog
    # that permanently blocks the unattended self-hosted runner.
    $badAccepted = [bool]($excel.Run(
        'TaxLawUpdater.TryLoadBatchFromTsvForTest', $invalidPath))
    if ($badAccepted) { throw 'Batch HOLD row with a limit was improperly accepted' }
    Assert-Value $batchSheet.Range('I6').Value2 55000 'Previous list survives failed batch'
    Assert-Value $batchSheet.Range('B10').Value2 5 'No rows lost on bad batch'
    # Approved numeric reason codes identify the unresolved field, not a limit.
    # Four reasons in one valid mixed batch: each HOLD remains visible while
    # the neighboring PROVISIONAL row retains its own amount. No re-calculation.
    $fieldReasons = @('PDF_G26_INCLUDED_REVIEW','PDF_G46_AMOUNT_REVIEW',
                      'PDF_G47_AMOUNT_REVIEW','UNDER16_REVIEW_REQUIRED')
    $fieldLabels = @('社会保険料等の内書き','基礎控除額の印字',
                     '所得金額調整控除額の印字','16歳未満の扶養人数')
    $fieldLines = @($batchLines)
    for ($k=0; $k -lt 4; $k++) {
        $fieldLines[2 + $k] = $fieldLines[2 + $k].Replace(
            'COMPLEX_DEDUCTIONS_SINGLE_ONLY', $fieldReasons[$k])
    }
    $fieldPath = Join-Path $dir 'synthetic-field-number-holds.tsv'
    [IO.File]::WriteAllLines($fieldPath, [string[]]$fieldLines, [Text.Encoding]::ASCII)
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',$fieldPath))) {
        throw 'BATCH_FIELD_NUMBER_HOLD_REJECTED'
    }
    for ($k=0; $k -lt 4; $k++) {
        $r = 7 + $k
        Assert-Value ([string]$batchSheet.Range("I$r").Value2) '' 'Field HOLD has no limit'
        Assert-Value ([string]$batchSheet.Range("J$r").Value2) 'HOLD／要確認' 'Field HOLD'
        if (-not ([string]$batchSheet.Range("K$r").Value2).Contains($fieldLabels[$k])) {
            throw 'BATCH_FIELD_HOLD_GUIDANCE_LOST'
        }
    }
    foreach ($badCase in @('UNKNOWN_FIELD','PROVISIONAL_WITH_HOLD_REASON')) {
        $badField = @($fieldLines)
        if ($badCase -eq 'UNKNOWN_FIELD') {
            $badField[5] = $badField[5].Replace($fieldReasons[3], 'PDF_G48_AMOUNT_REVIEW')
        } else {
            $badField[1] = $badField[1].Replace('SALARY_ONLY_HYPOTHESIS',$fieldReasons[0])
        }
        [IO.File]::WriteAllLines($fieldPath, [string[]]$badField, [Text.Encoding]::ASCII)
        if ([bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',$fieldPath))) {
            throw 'BATCH_NUMERIC_REASON_SCOPE_EXPANDED'
        }
        Assert-Value $batchSheet.Range('I6').Value2 55000 'Prior valid row preserved'
        if (-not ([string]$batchSheet.Range('K10').Value2).Contains($fieldLabels[3])) {
            throw 'BATCH_FIELD_HOLD_ROLLBACK_LOST'
        }
    }
    # Client case files must never contain unrelated bulk salary rows.
    $leakTarget = Join-Path $dir 'must-not-leak-other-taxpayers.xlsm'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.TrySaveCaseToFileForTest', $leakTarget))) $false 'Case save refuses a nonempty bulk list'
    if (Test-Path -LiteralPath $leakTarget) {
        throw 'Unrelated taxpayers were copied into a single-case file'
    }

    # v2 trace, one reference page and one HOLD page: each must become a
    # separate, clearly unverified A4 PDF, not a combined customer PDF.
    QA-Stage 'batch-individual-provisional-pdf-start'
    $reportHeader = $batchHead + [char]9 + (@(
        'R_SOURCE_YEAR','R_SOURCE_BASIC','R_RESIDENT_DEDUCTIONS',
        'R_RESIDENT_TAXABLE','R_RESIDENT_LEVY','R_SPECIAL_RATIO_PPM',
        'R_SPECIAL_CAP','R_MODEL_LOCALITY') -join [char]9)
    $v2Lines = @($reportHeader)
    $v2Lines += (@(1,2026,8800000,6850000,2871190,383900,2183340,
                  121000,'PROVISIONAL','AUTO_SOURCE_ASSUMPTION',
                  2025,630000,2671190,4178000,415200,695800,83040,'UNCERTAIN') -join [char]9)
    $v2Lines += (@(2,2026,8800000,6850000,2871190,383900,2183340,
                  '', 'HOLD','AUTO_SOURCE_HOLD','','','','','','','','') -join [char]9)
    $v2Path = Join-Path $dir 'synthetic-two-report-v2.tsv'
    [IO.File]::WriteAllLines($v2Path,[string[]]$v2Lines,[Text.Encoding]::ASCII)
    QA-Stage 'batch-v2-loader-call-start'
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest', $v2Path))) {
        $code = [long]($excel.Run('TaxLawUpdater.BatchLastInnerErrorForTest'))
        throw ('BATCH_V2_LOAD_REJECTED_CODE=' + $code)
    }
    QA-Stage 'batch-v2-loader-call-pass'
    Assert-Value $batchSheet.Range('L6').Value2 2025 'Source-year report trace saved'
    Assert-Value $batchSheet.Range('P6').Value2 415200 'Resident levy is kept with selected model'
    Assert-Value ([string]$batchSheet.Range('L7').Value2) '' 'HOLD report has no made-up model'
    $outputRoot = Join-Path $dir 'individual-pdf-qa-root'
    [IO.Directory]::CreateDirectory($outputRoot) | Out-Null
    if (-not [bool]($excel.Run('TaxLawUpdater.TryExportAllBatchReferencePDFsForTest',
                               $outputRoot))) {
        throw 'BATCH_V2_REPORT_EXPORT_REJECTED'
    }
    $pdfs = @(Get-ChildItem -LiteralPath $outputRoot -File -Recurse -Filter '*.pdf')
    Assert-Value $pdfs.Count 2 'Exactly two independent PDFs'
    if (-not (($pdfs.Name -join '|') -like '*ページ001*' -and
              ($pdfs.Name -join '|') -like '*ページ002*')) {
        throw 'PDF source-page attribution missing'
    }
    foreach ($pdf in $pdfs) {
        if ($pdf.Length -lt 500) { throw 'Empty individual PDF report' }
    }
    $reportSheet = $book.Worksheets.Item('自動試算根拠')
    Assert-Value $reportSheet.Visible 2 'Private report sheet is hidden again'
    Assert-Value ([string]$reportSheet.Range('B7').Value2) '' 'PDF template cleared salary after export'
    Assert-Value ([string]$reportSheet.Range('B15').Value2) '' 'PDF template cleared levy after export'
    $v2Bad = @($v2Lines)
    $v2Bad[2] = (@(2,2026,8800000,6850000,2871190,383900,2183340,
                   99999,'HOLD','AUTO_SOURCE_HOLD','','','','','','','','') -join [char]9)
    $v2BadPath = Join-Path $dir 'synthetic-v2-invalid.tsv'
    [IO.File]::WriteAllLines($v2BadPath,[string[]]$v2Bad,[Text.Encoding]::ASCII)
    $badV2Accepted = [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',
                                       $v2BadPath))
    if ($badV2Accepted) { throw 'Malformed v2 HOLD was accepted' }
    Assert-Value $batchSheet.Range('P6').Value2 415200 'Failed v2 load retained original trace'
    QA-Stage 'batch-individual-provisional-pdf-pass'

    # True v3 source name binding: synthetic names only, encoded in ASCII
    # to avoid any real identity in GitHub/Actions or log output.
    QA-Stage 'batch-e03-person-identity-v3-start'
    $firstName = '山田 太郎'
    $secondName = '佐藤 花子'
    $firstHex = '5C7175300020592A90CE'
    $secondHex = '4F5085E4002082B15B50'
    $v3Path = Join-Path $dir 'synthetic-two-person-v3.tsv'
    $v3Lines = @($reportHeader + [char]9 + 'RECIPIENT_NAME_HEX')
    $v3Lines += ($v2Lines[1] + [char]9 + $firstHex)
    $v3Lines += ($v2Lines[2] + [char]9 + $secondHex)
    [IO.File]::WriteAllLines($v3Path, [string[]]$v3Lines,[Text.Encoding]::ASCII)
    # Probe via the non-modal VBA wrapper. If rejected, report only the
    # numeric code, never source name, original PDF text or local path.
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',$v3Path))) {
        $code = [long]($excel.Run('TaxLawUpdater.BatchLastInnerErrorForTest'))
        throw ('E03_NAME_V3_REJECTED_CODE=' + $code)
    }
    QA-Stage 'batch-e03-person-v3-load-pass'
    Assert-Value ([string]$batchSheet.Range('A6').Value2) $firstName 'First E03 person at A6'
    Assert-Value ([string]$batchSheet.Range('A7').Value2) $secondName 'Second E03 person at A7'
    Assert-Value $batchSheet.Range('B6').Value2 1 'First identity has source page 1'
    Assert-Value $batchSheet.Range('B7').Value2 2 'Second identity has source page 2'
    Assert-Value $batchSheet.Range('P6').Value2 415200 'Name and levy share a row'
    $v3Root = Join-Path $dir 'name-bound-pdf-qa-root'
    [IO.Directory]::CreateDirectory($v3Root) | Out-Null
    QA-Stage 'batch-e03-person-v3-pdf-start'
    if (-not [bool]($excel.Run('TaxLawUpdater.TryExportAllBatchReferencePDFsForTest',
                               $v3Root))) {
        throw 'E03_NAME_V3_PDF_EXPORT_REJECTED'
    }
    QA-Stage 'batch-e03-person-v3-pdf-pass'
    $v3Pdfs = @(Get-ChildItem -LiteralPath $v3Root -File -Recurse -Filter '*.pdf')
    Assert-Value $v3Pdfs.Count 2 'Two source-page PDFs generated'
    Assert-Value ([string]$reportSheet.Range('B3').Value2) '' 'PDF cache has no remaining recipient name'
    $v3Invalid = @($v3Lines)
    $v3Invalid[1] = ($v2Lines[1] + [char]9 + '003D0043004D0044')
    $v3InvalidPath = Join-Path $dir 'synthetic-v3-malicious-name.tsv'
    [IO.File]::WriteAllLines($v3InvalidPath, [string[]]$v3Invalid,[Text.Encoding]::ASCII)
    if ([bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',
                          $v3InvalidPath))) {
        throw 'Formula-like E03 recipient name bypassed validation'
    }
    Assert-Value ([string]$batchSheet.Range('A6').Value2) $firstName 'Rejected v3 did not overwrite person'
    QA-Stage 'batch-e03-person-identity-v3-pass'
    # v4: a confirmed higher filing-only model comparison is an OPTIONAL
    # numeric note. The primary amount stays the no-filing/one-stop amount.
    # All names, tax figures and PDF source rows here are synthetic.
    QA-Stage 'batch-one-stop-mortgage-v4-notes-start'
    $v4Header = $reportHeader + [char]9 + 'RECIPIENT_NAME_HEX' +
                [char]9 + 'FILING_LIMIT'
    $v4Lines = @($v4Header)
    $v4First = (@(1,2026,8800000,6850000,2871190,383900,2183340,
                  121000,'PROVISIONAL','AUTO_ONE_STOP_HOUSING',
                  2026,670000,2671190,4178000,415200,695800,
                  83040,'UNCERTAIN',$firstHex,151000) -join [char]9)
    $v4Lines += $v4First
    $v4Lines += ($v2Lines[2].Replace('AUTO_SOURCE_HOLD',
                    'MORTGAGE_POSSIBLE_AMOUNT_MISSING') +
                    [char]9 + $secondHex + [char]9 + '')
    $v4Path = Join-Path $dir 'synthetic-batch-v4-mortgage-note.tsv'
    [IO.File]::WriteAllLines($v4Path,[string[]]$v4Lines,[Text.Encoding]::ASCII)
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',$v4Path))) {
        $code = [long]($excel.Run('TaxLawUpdater.BatchLastInnerErrorForTest'))
        throw ('MORTGAGE_V4_REJECTED_CODE=' + $code)
    }
    Assert-Value $batchSheet.Range('I6').Value2 121000 'Default one-stop limit unchanged by filing comparison'
    Assert-Value ([string]$batchSheet.Range('A6').Value2) $firstName 'V4 name and filing comparison stay on one row'
    Assert-Value ([string]$batchSheet.Range('K5').Value2) '備考（判定理由・両方式の差）' 'V4 batch notes column labeled clearly'
    $noteHeight = [double]$batchSheet.Range('K6').RowHeight
    if ($noteHeight -lt 54) {
        throw 'MORTGAGE_V4_NOTE_ROW_NOT_TALL_ENOUGH'
    }
    Assert-Value $batchSheet.Range('T6').Value2 151000 'Independent filing ceiling visible'
    Assert-Value ([string]$batchSheet.Range('T7').Value2) '' 'Unverified filing ceiling remains blank'
    $note = [string]$batchSheet.Range('K6').Value2
    if ($note -notlike '*ワンストップ*' -or
        $note -notlike '*確定申告の方が上限額増*' -or
        $note -notlike '*上限額増*') {
        throw 'MORTGAGE_V4_NOTE_NOT_VISIBLE_OR_NOT_MATCHED'
    }
    if ([string]$batchSheet.Range('K7').Value2 -like '*確定申告の方が上限額増*') {
        throw 'MORTGAGE_V4_COMPARISON_LEAKED_TO_HOLD_ROW'
    }
    if ([string]$batchSheet.Range('K7').Value2 -notlike
        '*住宅ローン控除可能額が不明*') {
        throw 'MORTGAGE_HOLD_REASON_NOT_VISIBLE'
    }
    $v4Invalid = @($v4Lines)
    $v4Invalid[1] = $v4First.Replace(([char]9 + '151000'),
                                    ([char]9 + '119500'))
    $v4BadPath = Join-Path $dir 'synthetic-batch-v4-low-comparison.tsv'
    [IO.File]::WriteAllLines($v4BadPath,[string[]]$v4Invalid,
                             [Text.Encoding]::ASCII)
    if ([bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest',
                         $v4BadPath))) {
        throw 'MORTGAGE_V4_BAD_FILING_CAP_ACCEPTED'
    }
    Assert-Value $batchSheet.Range('I6').Value2 121000 'Invalid filing cap did not change the base'
    Assert-Value ([string]$batchSheet.Range('K6').Value2) $note 'Rejected comparison leaves original remarks'
    Assert-Value $batchSheet.Range('T6').Value2 151000 'Rejected comparison retains filing ceiling'
    Assert-Value ([double]$batchSheet.Range('K6').RowHeight) $noteHeight 'Rejected comparison preserves readable wrapped height'
    QA-Stage 'batch-one-stop-mortgage-v4-notes-pass'
    QA-Stage 'batch-v5-editable-input-import-start'
    $editColumns = @(
        'EDIT_SOURCE_YEAR','EDIT_TARGET_YEAR','EDIT_MUNI_CLASS',
        'EDIT_FORMAT','EDIT_WARNINGS','EDIT_SALARY_GROSS',
        'EDIT_SALARY_REFERENCE','EDIT_INCOME_TAX_WITHHELD',
        'EDIT_SOCIAL_INSURANCE','EDIT_LIFE_NEW','EDIT_LIFE_OLD',
        'EDIT_MEDICAL_CARE','EDIT_ANNUITY_NEW','EDIT_ANNUITY_OLD',
        'EDIT_EARTHQUAKE_DEDUCTION_REFERENCE',
        'EDIT_OLD_LONG_PREMIUM_REFERENCE',
        'EDIT_SPOUSE_DEDUCTION_REFERENCE','EDIT_SPOUSE_INCOME_REFERENCE',
        'EDIT_SPOUSE_ELIGIBILITY_FLAG','EDIT_UNDER16_COUNT',
        'EDIT_SPECIAL_RELATIVE_COUNT',
        'EDIT_SPECIAL_RELATIVE_DEDUCTION_REFERENCE',
        'EDIT_INCOME_ADJUSTMENT','EDIT_MORTGAGE_CREDIT',
        'EDIT_MORTGAGE_POSSIBLE_CREDIT',
        'EDIT_MORTGAGE_OCCUPANCY_YEAR','EDIT_MORTGAGE_CLAIM_COUNT'
    )
    $v5Header = $v4Header + [char]9 + ($editColumns -join [char]9)
    $v5Extra = @(2026,2026,'STANDARD','PDF_TEXT','',7000000,
                 5200000,0,1000000,0,0,0,0,0,0,0,0,0,0,
                 0,0,0,0,278500,300000,2024,1)
    $v5Extra2 = @($v5Extra)
    $v5Extra2[7] = 284300   # without housing, year-end tax after surtax
    $v5Extra2[23] = 0
    $v5Extra2[24] = 0
    $v5Extra2[25] = 0
    $v5Extra2[26] = 0
    if ($v5Extra.Count -ne $editColumns.Count) {
        throw 'V5_EDIT_SOURCE_SCHEMA_FIXTURE_WRONG'
    }
    $v5Lines = @($v5Header)
    $v5Lines += $v4First + [char]9 + ($v5Extra -join [char]9)
    $v5Lines += $v4Lines[2] + [char]9 + ($v5Extra2 -join [char]9)
    $v5Path = Join-Path $dir 'synthetic-v5-per-person-edit.tsv'
    [IO.File]::WriteAllLines($v5Path,[string[]]$v5Lines,
                             [Text.Encoding]::ASCII)
    if (-not [bool]($excel.Run(
             'TaxLawUpdater.TryLoadBatchFromTsvForTest',$v5Path))) {
        $code = [long]($excel.Run('TaxLawUpdater.BatchLastInnerErrorForTest'))
        throw ('V5_SOURCE_EDITOR_NOT_LOADED_CODE=' + $code)
    }
    $batchEditor = $book.Worksheets.Item('一括入力修正')
    Assert-Value $batchEditor.Range('B6').Value2 1 'V5 detail source page is aligned'
    Assert-Value $batchEditor.Range('H6').Value2 7000000 'V5 detail salary amount'
    Assert-Value $batchEditor.Range('D6').Value2 2026 'V5 target income year'
    Assert-Value $batchSheet.Range('T6').Value2 151000 'V5 second filing mode retained'
    Assert-MacroAction ([string]$batchEditor.Buttons().Item('btnRecalculateBatchEdits').OnAction) 'FurusatoQA.xlsm!TaxLawUpdater.RecalculateBatchFromEditor' 'Batch editor button ownership'
    $batchEditor.Range('K6').Value2 = 2200000
    # The reader is intentionally not bundled into this isolated QA copy.
    # A recalculation attempt must fail without changing other persons,
    # the displayed ceiling, the derived total, or the user's corrections.
    if ([bool]($excel.Run('TaxLawUpdater.TryRecalculateBatchForTest'))) {
        throw 'BATCH_EDITOR_ACCEPTED_MISSING_READER'
    }
    Assert-Value $batchEditor.Range('K6').Value2 2200000 'Failed recalc retained correction'
    Assert-Value $batchSheet.Range('F6').Value2 2871190 'Failed recalc kept derived total'
    Assert-Value $batchSheet.Range('T6').Value2 151000 'Failed recalc kept filing amount'
    Assert-Value $batchSheet.Range('B7').Value2 2 'Failed recalc kept other person'
    if ($BatchBridgeOnly) {
        QA-Stage 'batch-source-only-bridge-start'
        $input = Join-Path $dir 'synthetic-editor-input.tsv'
        $output = Join-Path $dir 'synthetic-editor-output.tsv'
        $batchEditor.Range('K6').Value2 = 1000000
        # Independent per-person donation scenario, distinct from strict T cap.
        $batchEditor.Range('AI6').Value2 = 3000
        Assert-Value ([int]($excel.Run('TaxLawUpdater.ExportBatchEditsForTest'))) 2 'Excel shared editor export'
        if (-not (Test-Path -LiteralPath $input -PathType Leaf)) {
            throw 'BATCH_SOURCE_ONLY_INPUT_NOT_CREATED'
        }
        & python (Join-Path $PSScriptRoot 'withholding_reader.py') --input $input --output $output --batch-recalculate
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $output -PathType Leaf)) {
            throw 'BATCH_SOURCE_ONLY_PYTHON_RECALC_FAILED'
        }
        if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest', $output))) {
            throw ('BATCH_SOURCE_ONLY_EXCEL_IMPORT_REJECTED_CODE=' +
                   [long]($excel.Run('TaxLawUpdater.BatchLastInnerErrorForTest')))
        }
        Assert-EditedHousingScenario $batchSheet $batchEditor 1670000 109000 2000 'Source bridge baseline'
        Assert-Value $batchSheet.Range('U6').Value2 3000 'V6 independent trial donation preserved'
        Assert-Value $batchSheet.Range('V6').Value2 2005 'V6 tax-return burden for 3000 yen'
        Assert-Value $batchSheet.Range('W6').Value2 5 'V6 amount above 2000 yen shown separately'
        Assert-Value ([string]$batchSheet.Range('U7').Value2) '' 'Other person has no trial'
        Assert-Value $batchSheet.Range('B7').Value2 2 'Excel source bridge second taxpayer preserved'
        Remove-Item -LiteralPath $input,$output -Force
        $batchEditor.Range('K6').Value2 = 1100000
        Assert-Value ([int]($excel.Run('TaxLawUpdater.ExportBatchEditsForTest'))) 2 'Excel re-export with changed deduction'
        & python (Join-Path $PSScriptRoot 'withholding_reader.py') --input $input --output $output --batch-recalculate
        if ($LASTEXITCODE -ne 0) { throw 'BATCH_SOURCE_ONLY_SOCIAL_RECALC_FAILED' }
        if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest', $output))) {
            throw 'BATCH_SOURCE_ONLY_SOCIAL_IMPORT_FAILED'
        }
        Assert-EditedHousingScenario $batchSheet $batchEditor 1770000 106000 2000 'Source bridge social edit'
        Remove-Item -LiteralPath $input,$output -Force
        $batchEditor.Range('AD6').Value2 = 1
        $batchEditor.Range('AH6').Value2 = 0
        Assert-Value ([int]($excel.Run('TaxLawUpdater.ExportBatchEditsForTest'))) 2 'Excel re-export with general dependent'
        & python (Join-Path $PSScriptRoot 'withholding_reader.py') --input $input --output $output --batch-recalculate
        if ($LASTEXITCODE -ne 0) { throw 'BATCH_SOURCE_ONLY_FAMILY_RECALC_FAILED' }
        if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest', $output))) {
            throw 'BATCH_SOURCE_ONLY_FAMILY_IMPORT_FAILED'
        }
        Assert-EditedHousingScenario $batchSheet $batchEditor 2150000 85000 2000 'Source bridge family edit'
        Remove-Item -LiteralPath $input,$output -Force
        # Real unsupported scope must still fail closed, independently of
        # the deliberate allowance for stale printed withholding.
        $batchEditor.Range('AC6').Value2 = 2
        Assert-Value ([int]($excel.Run('TaxLawUpdater.ExportBatchEditsForTest'))) 2 'Excel export unsupported claims'
        & python (Join-Path $PSScriptRoot 'withholding_reader.py') --input $input --output $output --batch-recalculate
        if ($LASTEXITCODE -ne 0) { throw 'BATCH_SOURCE_ONLY_UNSUPPORTED_RECALC_FAILED' }
        if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchFromTsvForTest', $output))) {
            throw 'BATCH_SOURCE_ONLY_UNSUPPORTED_IMPORT_FAILED'
        }
        Assert-EditedHousingHold $batchSheet 'Source bridge multiple claims'
        QA-Stage 'batch-source-only-scenario-and-hold-pass'
        QA-Stage 'batch-source-only-bridge-pass'
        Write-Host 'QA_BATCH_SOURCE_BRIDGE_PASS_RELEASE_STILL_HOLD'
        if (-not $FullSyntheticSuite) {
            $passed = $true
            return
        }
        # Continue the *same* isolated workbook through all independent
        # 2025/2026 tax and VBA fixtures. Never imply that the blocked
        # bundled EXE, signed distribution or real-customer release passed.
        QA-Stage 'batch-source-full-synthetic-suite-continue'
    }
    if ($ReaderExecutable) {
        if (-not (Test-Path -LiteralPath $ReaderExecutable -PathType Leaf)) {
            throw 'BATCH_RECALC_TEST_READER_MISSING'
        }
        [IO.File]::Copy((Resolve-Path -LiteralPath $ReaderExecutable).Path,
                        (Join-Path $dir 'FurusatoDocumentReader.exe'))
        $batchEditor.Range('K6').Value2 = 1000000
        if (-not [bool]($excel.Run('TaxLawUpdater.TryRecalculateBatchForTest'))) {
        $stage = [long]($excel.Run('TaxLawUpdater.BatchRecalcLastStageForTest'))
        $vbaCode = [long]($excel.Run('TaxLawUpdater.BatchRecalcLastErrorForTest'))
        $exeCode = [long]($excel.Run('TaxLawUpdater.BatchRecalcLastExitCodeForTest'))
        throw ('BATCH_V5_RECALC_VALID_ROW_REJECTED stage=' + $stage +
               ' vba=' + $vbaCode + ' exe=' + $exeCode +
               ' attempts=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLaunchAttemptsForTest')))
        }
        Assert-EditedHousingScenario $batchSheet $batchEditor 1670000 109000 2000 'Packaged reader baseline'
        Assert-Value $batchSheet.Range('B7').Value2 2 'Other person page remains distinct'
        $batchEditor.Range('K6').Value2 = 1100000
        if (-not [bool]($excel.Run('TaxLawUpdater.TryRecalculateBatchForTest'))) {
            throw ('BATCH_V5_RECALC_SOCIAL_EDIT_REJECTED stage=' +
                   [long]($excel.Run('TaxLawUpdater.BatchRecalcLastStageForTest')) +
                   ' vba=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLastErrorForTest')) +
                   ' exe=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLastExitCodeForTest')) +
                    ' attempts=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLaunchAttemptsForTest')))
        }
        Assert-EditedHousingScenario $batchSheet $batchEditor 1770000 106000 2000 'Packaged reader social edit'
        Assert-Value $batchSheet.Range('B7').Value2 2 'Second person not mixed by recalculation'
    }
    QA-Stage 'batch-v5-editable-input-import-pass'
    # v6 extends the verified v5 schema with four adult dependent counts
    # and the operator-verified 2026 under-23 life-insurance condition.
    QA-Stage 'batch-v6-family-editor-start'
    $v6Fields = @('EDIT_DEPENDENT_GENERAL_COUNT', 'EDIT_DEPENDENT_SPECIAL_COUNT',
                  'EDIT_DEPENDENT_ELDERLY_COUNT',
                  'EDIT_DEPENDENT_COHABITING_ELDERLY_COUNT',
                  'EDIT_UNDER23_LIFE_ELIGIBLE_FLAG')
    $v6Header = $v5Header + [char]9 + ($v6Fields -join [char]9)
    $v6Rows = @($v6Header)
    $v6Rows += $v4First + [char]9 + ($v5Extra -join [char]9) + [char]9 +
               (@(1,0,0,0,0) -join [char]9)
    $v6Rows += $v4Lines[2] + [char]9 + ($v5Extra2 -join [char]9) + [char]9 +
               (@(0,0,0,0,0) -join [char]9)
    $v6Path = Join-Path $dir 'synthetic-v6-family-editor.tsv'
    [IO.File]::WriteAllLines($v6Path, [string[]]$v6Rows, [Text.Encoding]::ASCII)
    if (-not [bool]($excel.Run(
            'TaxLawUpdater.TryLoadBatchFromTsvForTest', $v6Path))) {
        throw 'BATCH_V6_FAMILY_EDITOR_NOT_LOADED'
    }
    Assert-Value $batchEditor.Range('AD6').Value2 1 'V6 general dependent category'
    Assert-Value $batchEditor.Range('AE6').Value2 0 'V6 special dependent category'
    Assert-Value $batchEditor.Range('AH6').Value2 0 'V6 under23 life confirmation'
    Assert-Value $batchEditor.Range('AD7').Value2 0 'V6 second person remains distinct'
    if ($ReaderExecutable) {
        # Recalculate the original mortgage row with ONE general dependent.
        # Preserve printed G08/G29 but model the new allocation and both limits.
        if (-not [bool]($excel.Run('TaxLawUpdater.TryRecalculateBatchForTest'))) {
            throw ('BATCH_V6_FAMILY_RECALC_REJECTED stage=' +
                   [long]($excel.Run('TaxLawUpdater.BatchRecalcLastStageForTest')) +
                   ' vba=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLastErrorForTest')) +
                   ' exe=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLastExitCodeForTest')) +
                    ' attempts=' + [long]($excel.Run('TaxLawUpdater.BatchRecalcLaunchAttemptsForTest')))
        }
        Assert-EditedHousingScenario $batchSheet $batchEditor 2050000 87000 2000 'Packaged reader family edit'
        $batchEditor.Range('AC6').Value2 = 2
        if (-not [bool]($excel.Run('TaxLawUpdater.TryRecalculateBatchForTest'))) {
            throw 'BATCH_V6_UNSUPPORTED_CLAIMS_RECALC_REJECTED'
        }
        Assert-EditedHousingHold $batchSheet 'Packaged reader multiple claims'
        # Same-year new occupancy is a manual filing-only scenario.
        $batchEditor.Range('AC6').Value2 = 1
        $batchEditor.Range('AB6').Value2 = 2026
        if (-not [bool]($excel.Run('TaxLawUpdater.TryRecalculateBatchForTest'))) {
            throw 'BATCH_FIRST_YEAR_RECALC_REJECTED'
        }
        Assert-Value ([string]$batchSheet.Range('I6').Value2) '' 'First year one-stop not applicable'
        Assert-Value ([string]$batchSheet.Range('J6').Value2) '参考額（仮）' 'First year provisional filing'
        if ([string]$batchSheet.Range('T6').Value2 -eq '') { throw 'BATCH_FIRST_YEAR_FILING_MISSING' }
        QA-Stage 'batch-first-year-filing-only-pass'
        QA-Stage 'batch-exe-scenario-and-hold-pass'
    }
    QA-Stage 'batch-v6-family-editor-pass'
    $individualSourceGross = [double]$batchEditor.Range('H6').Value2
    $individualSourceGross2 = [double]$batchEditor.Range('H7').Value2
    $individualYear = [double]$batchEditor.Range('D6').Value2
    $individualExtra = $book.Worksheets.Item('例外・分離課税')
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchPersonForTest',1))) {
        throw 'BATCH_SELECTED_PERSON_LOAD_FAILED'
    }
    Assert-Value $homeSheet.Range('B12').Value2 $individualSourceGross 'Selected batch person gross'
    Assert-Value $homeSheet.Range('B4').Value2 $individualYear 'Selected batch person year'
    Assert-Value $homeSheet.Range('D24').Value2 '確定申告' 'Selected batch person filing'
    Assert-Value $individualExtra.Range('B20').Value2 'REQUIRES_REVIEW' 'Selected batch person unverified'
    $individualExtra.Range('B12').Value2 = 12345.0
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchPersonForTest',2))) {
        throw 'BATCH_SECOND_SELECTED_PERSON_LOAD_FAILED'
    }
    Assert-Value $homeSheet.Range('B12').Value2 $individualSourceGross2 'Second selected person gross'
    Assert-Value ([string]$individualExtra.Range('B12').Value2) '' 'No previous individual extra income'
    Assert-Value $batchEditor.Range('H6').Value2 $individualSourceGross 'First batch row retained'
    if (-not [bool]($excel.Run('TaxLawUpdater.TryLoadBatchPersonForTest',0))) {
        throw 'BATCH_TEST_RESET_FAILED'
    }
    QA-Stage 'batch-selected-person-isolation-pass'
    [void]($excel.Run('TaxLawUpdater.ClearBatchOverview'))
    Assert-Value ([string]$batchSheet.Range('B6').Value2) '' 'Bulk wipe clears old salary rows'
    Assert-Value ([string]$batchSheet.Range('B10').Value2) '' 'Bulk wipe clears final row'
    Assert-Value ([string]$batchSheet.Range('P6').Value2) '' 'Bulk wipe clears hidden levy trace'
    Assert-Value ([string]$reportSheet.Range('B7').Value2) '' 'Bulk wipe clears cached report salary'
    Assert-Value ([string]$homeSheet.Range('B12').Value2) '' 'Bulk wipe leaves single-case inputs unaffected'
    QA-Stage 'batch-salary-only-five-list-pass'
    # Synthetic live Excel COM regression: the source total is audit-only;
    # the user-typed override persists across unrelated source edits; clearing
    # the override restores computed deductions. No customer data is used.
    QA-Stage 'prior-year-withholding-projection-start'
    $projectionRef = $book.Worksheets.Item('例外・分離課税')
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2025.0
    $homeSheet.Range('D33').Value2 = '未確認'
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $homeSheet.Range('B19:B24,D11:D23,D25,B33:B36').ClearContents()
    $homeSheet.Range('B25').Value2 = 'なし'
    $homeSheet.Range('D22').Value2 = '該当なし'
    $homeSheet.Range('D24').Value2 = '確定申告'
    $homeSheet.Range('D51').Value2 = '標準市町村'
    $projectionRef.Range('B13:B18,B20,B41,B43:B44').ClearContents()
    $projectionRef.Range('B14').Value2 = 1630000.0
    $projectionRef.Range('B15').Value2 = 5200000.0
    $projectionRef.Range('B16').Value2 = 90000.0
    $projectionRef.Range('B17').Value2 = 30000.0
    $projectionRef.Range('B20').Value2 = 'READY_FOR_EXCEL_CROSSCHECK'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('D34').Value2 '前年票→2026試算' 'Projection mode displayed'
    Assert-Value $homeSheet.Range('B13').Value2 5200000 '2026 salary re-evaluated'
    Assert-Value $homeSheet.Range('B31').Value2 1670000 '2026 deduction total +40000'
    Assert-Value $homeSheet.Range('D31').Value2 1630000 '2025 source deduction remains audit-only'
    Assert-Value $homeSheet.Range('B14').Value2 1670000 '2026 applied tax deduction total'
    Assert-Value $homeSheet.Range('B17').Value2 0 'Old-year life deduction not reused'
    Assert-Value $homeSheet.Range('B18').Value2 0 'Old-year earthquake deduction not reused'
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-030*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw 'Unconfirmed prior-year withholding escaped safe HOLD'
    }
    $homeSheet.Range('D33').Value2 = '確認済'
    $projectionRef.Range('B20').Value2 = 'VERIFIED_AFTER_CORRECTION'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Reviewed 2025 source 2026 projection'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Projected 2026 donation limit matches 2026 target'
    # Year-2025 G08=0 cannot be interpreted as the year-2026 tax
    # calculation having no withholding / being an unsupported return.
    $homeSheet.Range('B15').Value2 = 0.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Review stamp was silently reused after editing old-year G08'
    }
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Prior-year withholding of zero must not veto target-year estimate'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Prior-year withholding zero leaves 2026 estimate intact'
    $homeSheet.Range('B15').Value2 = 285800.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Projected source withholding reinstated after review'
    $projectionRef.Range('B43').Value2 = 100000.0
    $projectionRef.Range('B44').Value2 = 150000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-031*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw '2025 housing credit was reused in 2026 projection without confirmation'
    }
    $homeSheet.Range('D33').Value2 = '住宅控除なし'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Reviewed no housing credit in target year'
    $projectionRef.Range('B43:B44').ClearContents()
    # Old slip with NO housing credit: declaring "none" while the target
    # contains a mortgage credit MUST still HOLD. Even explicit zero is a
    # contradictory filled-in target-year input and must be removed.
    $homeSheet.Range('B33').Value2 = 0.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-032*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw 'No-credit confirmation contradicted an input without prior-year housing source'
    }
    $homeSheet.Range('B33').ClearContents()
    $homeSheet.Range('B34').Value2 = 200000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-032*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw 'No-credit confirmation contradicted 2026 mortgage possible credit'
    }
    $homeSheet.Range('B34').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Clearing contradicting mortgage inputs restores verified projection'
    $projectionRef.Range('B15').Value2 = 1300000.0
    $homeSheet.Range('B12').Value2 = 1950000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B13').Value2 1210000 '2025 salary reference cannot override 2026 salary table'
    # Gross=9m and a confirmed under-23 dependent: 2026 adjustment is
    # (9m-8.5m)/10=50,000 even if the 2025 source recorded something else.
    $projectionRef.Range('B13').Value2 = 12345.0
    $homeSheet.Range('B12').Value2 = 9000000.0
    $homeSheet.Range('B25').Value2 = 'あり'
    $homeSheet.Range('D23').Value2 = 1.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B13').Value2 7000000 '2025 source salary adjustment must not override 2026'
    $projectionRef.Range('B13').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B13').Value2 7000000 '2026 under23 salary adjustment independent of 2025 source'
    $homeSheet.Range('D23').ClearContents()
    $homeSheet.Range('B25').Value2 = 'なし'
    $projectionRef.Range('B13:B18,B20,B41,B43:B44').ClearContents()
    $homeSheet.Range('D33').Value2 = '未確認'
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12,B15:B16').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    # Mandatory official-review gate: 2025 source slips are evidence only.
    # Recalculate all 2026 income-tax and RESIDENT deductions independently
    # from the existing premium/family controls; no extra operator fields.
    # These are fictitious, non-identifying sources. No PDF enters Actions.
    QA-Stage 'prior-year-projection-independent-resident-compare-start'
    $projectionEngine = $book.Worksheets.Item('ふるさと納税限度額計算')
    $projectionResident = $book.Worksheets.Item('住民税再計算')
    $projectionAdditional = $book.Worksheets.Item('追加人的控除')
    $projectionCases = @()
    foreach ($sample in @(
        @{
            Name='ordinary'; OldG26=1705902; OldG08=276900
            OldLife=65000; OldEarth=10902
            NewLifePaid=50000; NewPensionPaid=50000; NewEarthPaid=10902
            Under16=0; NewNationalLife=65000; NewEarth=10902
            NewNationalDeductions=1745902; NewResidentLife=53000
            NewResidentEarth=5451; NewResidentDeductions=1488451
            NewResidentTaxable=3711000; NewResidentLevy=368500
            NewDonation=107000; EligibleUnder23=$false
        },
        @{
            Name='under23'; OldG26=1670000; OldG08=284300
            OldLife=40000; OldEarth=0
            NewLifePaid=120000; NewPensionPaid=0; NewEarthPaid=0
            Under16=1; NewNationalLife=60000; NewEarth=0
            NewNationalDeductions=1730000; NewResidentLife=28000
            NewResidentEarth=0; NewResidentDeductions=1458000
            NewResidentTaxable=3742000; NewResidentLevy=371600
            NewDonation=108000; EligibleUnder23=$true
        }
    )) {
        $settings.Range('B4').Value2 = 2026.0
        $homeSheet.Range('B4').Value2 = 2026.0
        $homeSheet.Range('B11').Value2 = 2025.0
        $homeSheet.Range('B12').Value2 = 7000000.0
        $homeSheet.Range('B15').Value2 = [double]$sample.OldG08
        $homeSheet.Range('B16').Value2 = 1000000.0
        $homeSheet.Range('B19:B24,D11:D23,D25,B33:B36').ClearContents()
        $homeSheet.Range('B19').Value2 = [double]$sample.NewLifePaid
        $homeSheet.Range('B21').Value2 = [double]$sample.NewPensionPaid
        $homeSheet.Range('B24').Value2 = [double]$sample.NewEarthPaid
        $homeSheet.Range('B25').Value2 = $(if ($sample.EligibleUnder23) { 'あり' } else { 'なし' })
        if ($sample.Under16 -gt 0) {
            $homeSheet.Range('D23').Value2 = [double]$sample.Under16
        }
        $homeSheet.Range('D22').Value2 = '該当なし'
        $homeSheet.Range('D24').Value2 = 'ワンストップ'
        $homeSheet.Range('D33').Value2 = '未確認'
        $projectionRef.Range('B13:B18,B20,B41,B43:B44').ClearContents()
        $projectionRef.Range('B14').Value2 = [double]$sample.OldG26
        $projectionRef.Range('B15').Value2 = 5200000.0
        $projectionRef.Range('B16').Value2 = [double]$sample.OldLife
        $projectionRef.Range('B17').Value2 = [double]$sample.OldEarth
        $projectionRef.Range('B20').Value2 = 'READY_FOR_EXCEL_CROSSCHECK'
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('D31').Value2 $sample.OldG26 ('Historical slip G26 '+$sample.Name)
        Assert-Value $homeSheet.Range('B31').Value2 $sample.NewNationalDeductions ('2026 national target not prior G26 '+$sample.Name)
        Assert-Value $homeSheet.Range('B17').Value2 $sample.NewNationalLife ('2026 national life '+$sample.Name)
        Assert-Value $homeSheet.Range('B18').Value2 $sample.NewEarth ('2026 national earthquake '+$sample.Name)
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-030*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '') {
            throw ('Unverified historical-source projection escaped HOLD '+$sample.Name)
        }
        $homeSheet.Range('D33').Value2 = '確認済'
        $projectionRef.Range('B20').Value2 = 'VERIFIED_AFTER_CORRECTION'
        $excel.Run('TaxLawUpdater.RecalculateCase')
        $projectionRef.Range('B41').Value2 = [string]$projectionRef.Range('B42').Value2
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Verified 2026 projection '+$sample.Name)
        Assert-Value $projectionEngine.Range('H24').Value2 $sample.NewResidentLife ('Resident life '+$sample.Name)
        Assert-Value $projectionEngine.Range('H25').Value2 $sample.NewResidentEarth ('Resident earthquake '+$sample.Name)
        Assert-Value $projectionResident.Range('B6').Value2 $sample.NewResidentTaxable ('Direct resident taxable '+$sample.Name)
        Assert-Value $homeSheet.Range('D8').Value2 $sample.NewResidentLevy ('2026 resident levy '+$sample.Name)
        Assert-Value $homeSheet.Range('B8').Value2 $sample.NewDonation ('2026 projected donation '+$sample.Name)
        $observedResidentDeductions = [int][double]$homeSheet.Range('B16').Value2
        foreach ($piece in @('H15','H24','H25','H38','H40')) {
            $observedResidentDeductions += [int][double]$projectionEngine.Range($piece).Value2
        }
        $observedResidentDeductions += [int][double]$projectionAdditional.Range('D12').Value2
        Assert-Value $observedResidentDeductions $sample.NewResidentDeductions ('Resident deductions sum '+$sample.Name)
        $insurance = @{
            new_life=[int]$sample.NewLifePaid; old_life=0; care=0
            new_pension=[int]$sample.NewPensionPaid; old_pension=0
            earthquake=[int]$sample.NewEarthPaid; old_long=0
            life_reference=[int]$sample.NewNationalLife
            earthquake_reference=[int]$sample.NewEarth
            distinct_earthquake_contracts_confirmed=$true
            no_2026_under23_life_exception_confirmed=(-not $sample.EligibleUnder23)
        }
        if ($sample.EligibleUnder23) {
            $insurance.verified_2026_under23_dependent=$true
        }
        $projectionCases += @{
            source_year=2025; target_year=2026
            source=@{
                salary_gross=7000000; salary_reference=5200000
                deductions_reference=[int]$sample.OldG26
                income_tax_withheld=[int]$sample.OldG08
                social_insurance=1000000
            }
            target=@{
                salary_gross=7000000
                salary_income=[int][double]$homeSheet.Range('B13').Value2
                social_insurance=1000000
            }
            family=@{
                spouse='none'; general=0; special=0; elderly=0
                cohabiting_elderly=0; under16=[int]$sample.Under16
            }
            insurance=$insurance
            municipality='designated'
            confirmations=@{
                target_pay_and_insurance_reviewed=$true
                family_eligibility_reviewed=$true
                municipality_reviewed=$true
                one_stop_filing_confirmed=$true
                no_other_income_or_credits=$true
                no_unverified_manual_overrides=$true
                source_deductions_not_reused=$true
            }
            workbook=@{
                source_deductions_reference=[int][double]$homeSheet.Range('D31').Value2
                target_salary_income=[int][double]$homeSheet.Range('B13').Value2
                national_life=[int][double]$homeSheet.Range('B17').Value2
                national_earthquake=[int][double]$homeSheet.Range('B18').Value2
                national_deductions=[int][double]$homeSheet.Range('B31').Value2
                resident_life=[int][double]$projectionEngine.Range('H24').Value2
                resident_earthquake=[int][double]$projectionEngine.Range('H25').Value2
                resident_deductions=[int]$observedResidentDeductions
                resident_taxable_income=[int][double]$projectionResident.Range('B6').Value2
                resident_income_levy=[int][double]$homeSheet.Range('D8').Value2
                donation_limit=[int][double]$homeSheet.Range('B8').Value2
            }
        }
        QA-Stage ('prior-year-projection-'+$sample.Name+'-resident-check-pass')
    }
    $projectionInputJson = Join-Path $env:RUNNER_TEMP (
        'furusato_synthetic_prior_projection_'+[guid]::NewGuid().ToString('N')+'.json')
    try {
        [IO.File]::WriteAllText($projectionInputJson,
            (ConvertTo-Json -InputObject @($projectionCases) -Depth 12),
            [Text.UTF8Encoding]::new($false))
        & python .\tools\audit_prior_year_projection.py --input $projectionInputJson --min-cases 2
        if ($LASTEXITCODE -ne 0) {
            throw '2025-to-2026 Excel projection differs from independent resident deduction oracle'
        }
    } finally {
        Remove-Item -LiteralPath $projectionInputJson -Force -ErrorAction SilentlyContinue
    }
    QA-Stage 'prior-year-projection-independent-resident-compare-pass'
    $homeSheet.Range('B19:B24,D11:D23,D25,B33:B36').ClearContents()
    $homeSheet.Range('B25').Value2 = 'なし'
    $homeSheet.Range('D33').Value2 = '未確認'
    $homeSheet.Range('D24').Value2 = '確定申告'
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12,B15:B16').ClearContents()
    $projectionRef.Range('B13:B18,B20,B41,B43:B44').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'prior-year-withholding-projection-pass'
    QA-Stage 'deduction-override-synthetic-start'
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B31').Value2 1670000 'Computed deduction total baseline'
    Assert-Value $homeSheet.Range('B14').Value2 1670000 'Effective deduction without override'
    Assert-Value ([string]$homeSheet.Range('D26').Value2) '自動再計算' 'Automatic deduction mode'
    $homeSheet.Range('D25').Value2 = 1800000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B14').Value2 1800000 'Manual override amount used'
    if ([string]$homeSheet.Range('D26').Value2 -notlike '*上書き中*') {
        throw 'Manual override warning was not displayed'
    }
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-038*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '' -or
        [string]$homeSheet.Range('D8').Value2 -ne '') {
        throw 'Unverified deduction override escaped HOLD'
    }
    $homeSheet.Range('B16').Value2 = 1050000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B31').Value2 1720000 'Automatic amount follows insurance edit'
    Assert-Value $homeSheet.Range('B14').Value2 1800000 'Override must not silently follow edit'
    $homeSheet.Range('D25').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B14').Value2 1720000 'Removing override restores automatic amount'
    Assert-Value ([string]$homeSheet.Range('D26').Value2) '自動再計算' 'Mode restored after clearing override'
    $sourceAudit = $book.Worksheets.Item('例外・分離課税')
    $sourceAudit.Range('B14').Value2 = 1950000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B14').Value2 1720000 'Source document total must not override calculation'
    Assert-Value $homeSheet.Range('D31').Value2 1950000 'Source total retained separately'
    if ([string]$homeSheet.Range('B28').Value2 -notlike '*原票の所得控除合計*') {
        throw 'Unreviewed source/automatic total mismatch did not HOLD'
    }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Unreviewed source discrepancy hides limit'
    # Zero-dialog preview acceptance on the disposable CI workbook.
    # "AUTO_REFERENCE" can show a caveated hypothetical from B45, while
    # B28 remains HOLD and no verified report can be printed or exported.
    $homeSheet.Range('D51').Value2 = '条例差・不明'
    # Real bundled workbook uses a string-valued B4 ("2026") while VBA
    # writes a numeric Long into B47. Equality without coercion is FALSE.
    $previousYearValue = $homeSheet.Range('B4').Value2
    $previousYearFormat = $homeSheet.Range('B4').NumberFormat
    $homeSheet.Range('B4').NumberFormat = '@'
    $homeSheet.Range('B4').Value2 = '2026'
    if ($homeSheet.Range('B4').Value2 -isnot [string]) {
        throw 'Text-valued tax year fixture was not applied'
    }
    $sourceAudit.Range('B45').Value2 = 100000.0
    $sourceAudit.Range('B46').Value2 = 'AUTO_REFERENCE'
    $sourceAudit.Range('B47').Value2 = 2026.0
    $sourceAudit.Range('B48').Value2 = 'SALARY_ONLY_ASSUMED'
    $excel.Calculate()
    $sourceAudit.Range('B49').Value2 = [string]$sourceAudit.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 100000 'Source-only number is immediately visible'
    if ([string]$homeSheet.Range('A9').Value2 -notlike '*限度額未確定*') {
        throw 'Source-only warning was lost after Excel calculation'
    }
    if ([string]$homeSheet.Range('A9').Formula -ne '=F9') {
        throw 'Source-only warning formula was replaced by masking'
    }
    if ([string]$homeSheet.Range('A8').Value2 -notlike '*自動参考額*') {
        throw 'Source-only amount is not clearly labelled as provisional'
    }
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常' -or
        [string]$homeSheet.Range('D8').Value2 -ne '') {
        throw 'Source-only amount bypassed the detailed verification HOLD'
    }
    $sourceAudit.Range('B45').Value2 = 120000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Editing preview value invalidates cached reference'
    $sourceAudit.Range('B45:B49').ClearContents()
    $homeSheet.Range('B4').NumberFormat = $previousYearFormat
    # Excel/PowerShell COM setter can reject a Double assigned into
    # the original text-valued year cell. Restore its canonical string.
    $homeSheet.Range('B4').Value2 = [string]$previousYearValue
    $homeSheet.Range('D51').Value2 = '標準市町村'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Removed preview never shows stale amount'
    # Model the state stored by ReviewWithholding after an EXPLICIT
    # confirmation. A later input edit MUST revoke that exact attestation,
    # even if the review status itself remains VERIFIED_AFTER_CORRECTION.
    $fingerprint = [string]$sourceAudit.Range('B42').Value2
    # The builder has 102 always-present inputs plus the conditional B50
    # confirmation for gross salary above 8.5m. Its formula always contains
    # 103 LEN calls, but the evaluated low-salary snapshot has only 102.
    # D24 remains duplicated intentionally for compatibility.
    $expectedBaseSegments = 102
    $expectedFormulaSegments = $expectedBaseSegments + 1
    $formula = [string]$sourceAudit.Range('B42').Formula
    if ([regex]::Matches($formula, 'LEN\(').Count -ne $expectedFormulaSegments -or
        $formula -notmatch 'F49\)' -or $formula -notmatch 'F50\)' -or
        $formula -notmatch 'B50\)' -or $formula -notmatch 'B12\)>8500000') {
        throw 'Source review formula missing required unconditional or conditional length-prefixed inputs'
    }
    function Assert-SourceSnapshot([string]$snapshot, [int]$expectedSegments) {
        # Parse lengths rather than split on "|" (a field may contain "|").
        $position = 0
        for ($segment = 0; $segment -lt $expectedSegments; $segment++) {
            $match = [regex]::Match($snapshot.Substring($position), '^([0-9]+):')
            if (-not $match.Success) { throw 'Source review snapshot invalid length prefix' }
            $length = [int]$match.Groups[1].Value
            $position += $match.Length + $length
            if ($position -gt $snapshot.Length) { throw 'Source review snapshot truncated' }
            if ($segment -lt ($expectedSegments - 1)) {
                if ($position -ge $snapshot.Length -or $snapshot[$position] -ne '|') {
                    throw 'Source review snapshot invalid separator'
                }
                $position++
            }
        }
        if ($position -ne $snapshot.Length) { throw 'Source review snapshot unexpected suffix' }
    }
    Assert-SourceSnapshot $fingerprint $expectedBaseSegments
    $snapshotGross = $homeSheet.Range('B12').Value2
    $snapshotConfirmation = $sourceAudit.Range('B50').Value2
    try {
        $homeSheet.Range('B12').Value2 = 8500000.0
        $sourceAudit.Range('B50').Value2 = '未確認'
        $excel.Calculate()
        $atBoundary = [string]$sourceAudit.Range('B42').Value2
        Assert-SourceSnapshot $atBoundary $expectedBaseSegments
        $confirmation = '2026 双方非該当を確認'
        $sourceAudit.Range('B50').Value2 = $confirmation
        $excel.Calculate()
        Assert-Value ([string]$sourceAudit.Range('B42').Value2) $atBoundary 'B50 does not alter low-income snapshot'
        $homeSheet.Range('B12').Value2 = 8500001.0
        $excel.Calculate()
        $aboveBoundary = [string]$sourceAudit.Range('B42').Value2
        Assert-SourceSnapshot $aboveBoundary $expectedFormulaSegments
        $suffix = '|' + $confirmation.Length + ':' + $confirmation
        if (-not $aboveBoundary.EndsWith($suffix, [StringComparison]::Ordinal)) {
            throw 'High-income snapshot missing exact B50 attestation'
        }
        $sourceAudit.Range('B50').Value2 = '未確認'
        $excel.Calculate()
        $changedConfirmation = [string]$sourceAudit.Range('B42').Value2
        Assert-SourceSnapshot $changedConfirmation $expectedFormulaSegments
        $changedSuffix = '|' + ('未確認').Length + ':未確認'
        Assert-Value $changedConfirmation ($aboveBoundary.Substring(0, $aboveBoundary.Length - $suffix.Length) + $changedSuffix) 'High-income snapshot changes only conditional B50 segment'
    } finally {
        $homeSheet.Range('B12').Value2 = [double]$snapshotGross
        if ([string]$snapshotConfirmation -eq '') {
            $sourceAudit.Range('B50').ClearContents()
        } else {
            $sourceAudit.Range('B50').Value2 = [string]$snapshotConfirmation
        }
        $excel.Calculate()
    }
    Assert-Value ([string]$sourceAudit.Range('B42').Value2) $fingerprint 'Original source snapshot restored after boundary fixtures'
    QA-Stage 'source-review-conditional-snapshot-boundaries-pass'
    $sourceAudit.Range('B41').Value2 = $fingerprint
    $sourceAudit.Range('B20').Value2 = 'VERIFIED_AFTER_CORRECTION'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Exact confirmed input snapshot is accepted'
    $homeSheet.Range('B16').Value2 = 1060000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Changing social insurance kept an old PDF confirmation alive'
    }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Edited input revokes confirmed donation limit'
    $homeSheet.Range('B16').Value2 = 1050000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Restoring the exact reviewed input restores consistency'
    $homeSheet.Range('D25').Value2 = 1800000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Manual deduction override reused a prior confirmation'
    }
    $homeSheet.Range('D25').ClearContents()
    $sourceAudit.Range('B14').Value2 = 1940000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Editing the source deduction total reused a prior confirmation'
    }
    $sourceAudit.Range('B20:B20').ClearContents()
    $sourceAudit.Range('B41').ClearContents()
    $sourceAudit.Range('B14').ClearContents()
    $homeSheet.Range('B12').ClearContents()
    $homeSheet.Range('B15').ClearContents()
    $homeSheet.Range('B16').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'deduction-override-synthetic-pass'
    # Independently reconciled, five differently-earning 19-22-year-olds.
    # First three reuse the old user-entry cells and all five share the
    # same explicit eligibility controls.  National and resident tax
    # deductions must not be double-counted when people 4+ are added.
    QA-Stage 'multi-relative-independent-com-start'
    $engineSheet = $book.Worksheets.Item('ふるさと納税限度額計算')
    $relativeSheet = $book.Worksheets.Item('特定親族明細')
    Assert-Value $relativeSheet.Visible -1 '30-person relative detail visible'
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $homeSheet.Range('B25').Value2 = 'あり'
    $homeSheet.Range('D22').Value2 = '該当なし'
    # Use the one-stop mode for this plain salary-only family fixture.
    # Return-mode cases already carry a separate marginal-tax safety HOLD.
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    foreach ($p in @(
        @{ Row=4; Income=500000; Age=20; Tax=630000; Levy=450000; Category='特定扶養親族' },
        @{ Row=5; Income=900000; Age=21; Tax=610000; Levy=450000; Category='特定親族特別控除' },
        @{ Row=6; Income=1030000; Age=22; Tax=310000; Levy=310000; Category='特定親族特別控除' },
        @{ Row=7; Income=950001; Age=19; Tax=410000; Levy=410000; Category='特定親族特別控除' },
        @{ Row=8; Income=1230000; Age=20; Tax=30000; Levy=30000; Category='特定親族特別控除' }
    )) {
        $row = [int]$p.Row
        $relativeSheet.Cells.Item($row,2).Value2 = [double]$p.Age
        if ($row -le 6) {
            $homeSheet.Range(('D' + ($row + 10))).Value2 = [double]$p.Income
        } else {
            $relativeSheet.Cells.Item($row,3).Value2 = [double]$p.Income
        }
        $relativeSheet.Cells.Item($row,4).Value2 = '要件確認済'
    }
    $excel.Run('TaxLawUpdater.RecalculateCase')
    foreach ($p in @(
        @{ Row=4; Tax=630000; Levy=450000; Category='特定扶養親族' },
        @{ Row=5; Tax=610000; Levy=450000; Category='特定親族特別控除' },
        @{ Row=6; Tax=310000; Levy=310000; Category='特定親族特別控除' },
        @{ Row=7; Tax=410000; Levy=410000; Category='特定親族特別控除' },
        @{ Row=8; Tax=30000; Levy=30000; Category='特定親族特別控除' }
    )) {
        $row=[int]$p.Row
        Assert-Value $relativeSheet.Cells.Item($row,5).Value2 $p.Tax ('Income-tax relative ' + $row)
        Assert-Value $relativeSheet.Cells.Item($row,6).Value2 $p.Levy ('Resident-tax relative ' + $row)
        Assert-Value ([string]$relativeSheet.Cells.Item($row,7).Value2) $p.Category ('Income-year classification ' + $row)
    }
    Assert-Value $relativeSheet.Range('E10').Value2 1990000 'Five-person income-tax deduction total'
    Assert-Value $relativeSheet.Range('F10').Value2 1650000 'Five-person resident-tax deduction total'
    Assert-Value $engineSheet.Range('F38').Value2 1990000 'Engine includes each relative exactly once'
    Assert-Value $engineSheet.Range('H38').Value2 1650000 'Engine resident deductions do not repeat'
    Assert-Value $homeSheet.Range('B31').Value2 3660000 'Five-person overall income-tax deductions'
    Assert-Value $homeSheet.Range('B14').Value2 3660000 'Five-person applied deduction total'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'All relatives individually reviewed'
    # A G72/G74 source count describes the four SPECIAL relatives only,
    # not the separate 500,000-yen regular special dependent.
    Assert-Value $relativeSheet.Range('E11').Value2 4 'Four special-relatives rather than five relatives total'
    Assert-Value $relativeSheet.Range('E12').Value2 1360000 'Four-special-relative G74 income-tax total'
    $sourceAudit.Range('B38').Value2 = 4.0
    $sourceAudit.Range('B39').Value2 = 1360000.0
    # Exercise the *real VBA* source reconciler rather than copying the
    # verified label/stamp without checking that G72/G74 are coherent.
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))) 'OK' 'Four-person G72/G74 reconciliation'
    # An EXPLICIT G72=0 means there are no special-relative deductions.
    # It must not be treated like a blank source field; otherwise source
    # verification could silently accept newly entered special relatives.
    $sourceAudit.Range('B38').Value2 = 0.0
    $sourceAudit.Range('B39').Value2 = 0.0
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*人数分*') { throw 'Explicit G72=0 failed to detect four special relatives' }
    $sourceAudit.Range('B38').ClearContents()
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*人数分*') { throw 'Explicit G74=0 without G72 ignored four special relatives' }
    $sourceAudit.Range('B38').Value2 = 0.0
    $relativeSheet.Range('D5:D8').Value2 = '対象外'
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))) 'OK' 'G72=0 accepts regular special dependent only'
    $relativeSheet.Range('D5:D8').Value2 = '要件確認済'
    $sourceAudit.Range('B38').Value2 = 4.0
    $sourceAudit.Range('B39').Value2 = 1360000.0
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))) 'OK' 'Source restored after zero-count checks'
    QA-Stage 'special-relative-source-explicit-zero-pass'
    $sourceAudit.Range('B39').Value2 = 1360001.0
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*G74*') {
        throw 'One-yen discrepant G74 source total was not rejected'
    }
    $sourceAudit.Range('B39').Value2 = 1360000.0
    $sourceAudit.Range('B38').Value2 = 5.0
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*人数分*') { throw 'Five asserted G72 but only four confirmed relatives were accepted' }
    $sourceAudit.Range('B38').Value2 = 6.0
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*上限*') { throw 'G72 count 6 was accepted' }
    $sourceAudit.Range('B38').Value2 = 4.5
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*整数*') { throw 'Fractional G72 count was accepted' }
    $sourceAudit.Range('B38').Value2 = 4.0
    $relativeSheet.Range('D8').Value2 = '未確認'
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*未確認*') { throw 'Unconfirmed fifth relative bypassed the source audit' }
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    # Person 5 is already one of the four special-relatives (row8).
    # Increasing that person's income-based deduction changes G74 but NOT G72.
    $relativeSheet.Range('B8').Value2 = 21.0
    $relativeSheet.Range('C8').Value2 = 850000.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('E8').Value2 630000 'Fifth relative income-tax amount'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 'Fifth relative resident-tax amount'
    Assert-Value $relativeSheet.Range('E10').Value2 2590000 'Revised fifth relative included in national total'
    Assert-Value $relativeSheet.Range('F10').Value2 2070000 'Revised fifth relative included in municipal total'
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*G74*') { throw 'Changed fifth relative G74 deduction was not detected' }
    $sourceAudit.Range('B39').Value2 = 1960000.0
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))) 'OK' 'Four special relatives with updated fifth amount'

    # Convert the previously regular first relative to a special relative.
    # Now ALL five are special: the real G72 count must be five.
    $homeSheet.Range('D14').Value2 = 900000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$relativeSheet.Range('G4').Value2) '特定親族特別控除' 'First relative converted to special'
    Assert-Value $relativeSheet.Range('E10').Value2 2570000 'Five special-relative national total'
    Assert-Value $relativeSheet.Range('F10').Value2 2070000 'Five special-relative municipal total'
    $errorText = [string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))
    if ($errorText -notlike '*人数分*') { throw 'Fifth special relative was omitted from G72 count review' }
    $sourceAudit.Range('B38').Value2 = 5.0
    $sourceAudit.Range('B39').Value2 = 2570000.0
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))) 'OK' 'Five truly special relatives and exact G74'

    # Restore the original five-person scenario for subsequent snapshot tests.
    $homeSheet.Range('D14').Value2 = 500000.0
    $relativeSheet.Range('B8').Value2 = 20.0
    $relativeSheet.Range('C8').Value2 = 1230000.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $sourceAudit.Range('B38').Value2 = 4.0
    $sourceAudit.Range('B39').Value2 = 1360000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('E10').Value2 1990000 'Restored five-person original national deduction'
    Assert-Value $relativeSheet.Range('F10').Value2 1650000 'Restored five-person original municipal deduction'
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpecialRelativeSourceCheckForTest'))) 'OK' 'Restored original G72/G74 count and amount'
    QA-Stage 'special-relative-source-g72-g74-person-by-person-pass'
    $sourceAudit.Range('B14').Value2 = 3660000.0
    $sourceAudit.Range('B20').Value2 = 'VERIFIED_AFTER_CORRECTION'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $sourceAudit.Range('B41').Value2 = [string]$sourceAudit.Range('B42').Value2
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'G72/G74 person-specific source snapshot'
    $relativeSheet.Range('C7').Value2 = 1050000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Changing fourth person revokes verified source snapshot'
    $relativeSheet.Range('C7').Value2 = 950001.0
    $sourceAudit.Range('B14,B20,B38:B39,B41').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Clearing verified source returns to independent calculations'
    # All five permitted slots are exercised.  This fifth slot must
    # enforce age/eligibility and respect the different 2025/2026 thresholds.
    $relativeSheet.Range('C8').Value2 = 600000.0
    $relativeSheet.Range('B8').Value2 = 20.0
    $relativeSheet.Range('D8').Value2 = '未確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$relativeSheet.Range('G8').Value2) '要確認' 'Unconfirmed fifth relative is held'
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Unconfirmed fifth relative masks donation limit'
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('E8').Value2 630000 'Fifth person individually calculated'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Fifth person review clears HOLD'
    $relativeSheet.Range('B8').Value2 = 23.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$relativeSheet.Range('G8').Value2) '要確認' 'Non-eligible age cannot be confirmed'
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Out-of-range age masks donation limit'
    $relativeSheet.Range('D8').Value2 = '対象外'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('E8').Value2 0 'Explicitly excluded relative adds zero'
    # 600,000-yen income is special-relative in 2025 but dependent in 2026.
    $relativeSheet.Range('B8').Value2 = 20.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $settings.Range('B4').Value2 = 2025.0
    $homeSheet.Range('B4').Value2 = 2025.0
    $homeSheet.Range('B11').Value2 = 2025.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$relativeSheet.Range('G8').Value2) '特定親族特別控除' '2025 income limit'
    Assert-Value $relativeSheet.Range('E8').Value2 630000 '2025 independent income-tax boundary'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 '2025 independent resident-tax boundary'
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value ([string]$relativeSheet.Range('G8').Value2) '特定扶養親族' '2026 income limit'
    # The sixth row is not a permitted editable relative and must have no
    # classification/formula; only rows 4-8 belong to this model.
    Assert-Value ([string]$relativeSheet.Range('G9').Formula) '' 'Sixth relative cannot be calculated'
    $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
    $relativeSheet.Range('D4:D8').Value2 = '未確認'
    $homeSheet.Range('D14:D16').ClearContents()
    $homeSheet.Range('B12').ClearContents()
    $homeSheet.Range('B15').ClearContents()
    $homeSheet.Range('B16').ClearContents()
    $homeSheet.Range('B25').Value2 = 'なし'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'multi-relative-independent-com-pass'
    # A household with ONLY special-relative deductions has no regular
    # under-23 dependent; "なし" must not be rejected merely because an
    # individual special relative was entered in the first legacy slot.
    QA-Stage 'special-relative-only-under23-switch-start'
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $homeSheet.Range('D14').Value2 = 900000.0
    $relativeSheet.Range('B4').Value2 = 20.0
    $relativeSheet.Range('D4').Value2 = '要件確認済'
    $homeSheet.Range('B25').Value2 = 'なし'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('G4').Value2 '特定親族特別控除' 'Special-relative only person'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Special-relative-only household requires no regular dependent'
    $homeSheet.Range('D14').Value2 = 500000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Regular 19-22 dependent without under-23 declaration was accepted'
    }
    $homeSheet.Range('D14').ClearContents()
    $relativeSheet.Range('B4').ClearContents()
    $relativeSheet.Range('D4').Value2 = '未確認'
    $homeSheet.Range('B12').ClearContents()
    $homeSheet.Range('B15').ClearContents()
    $homeSheet.Range('B16').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'special-relative-only-under23-switch-pass'
    # Statutory special-relative deduction edge cases, all synthetic.
    $familyBands = @(
        @{ Year=2025; Income=580000; Expected=0 },
        @{ Year=2025; Income=580001; Expected=630000 },
        @{ Year=2026; Income=620000; Expected=0 },
        @{ Year=2026; Income=620001; Expected=630000 },
        @{ Year=2026; Income=850000; Expected=630000 },
        @{ Year=2026; Income=850001; Expected=610000 },
        @{ Year=2026; Income=900001; Expected=510000 },
        @{ Year=2026; Income=1200001; Expected=30000 },
        @{ Year=2026; Income=1230001; Expected=0 }
    )
    foreach ($band in $familyBands) {
        $actual = [double]($excel.Run('TaxLawUpdater.SpecialRelativeTaxDeduction',
                                     [double]$band.Income, [int]$band.Year))
        Assert-Value $actual $band.Expected ('Special relative income ' + $band.Year + ' / ' + $band.Income)
    }
    QA-Stage 'special-relative-income-bands-pass'
    QA-Stage 'print-setup-validation-start'
    Assert-PrintConfiguration $homeSheet 'Home' '\$A\$1:\$D\$39'
    Assert-PrintConfiguration $detail 'Detail' '\$A\$1:\$D\$23'
    QA-Stage 'print-setup-validation-done'
    foreach ($year in @(2025, 2026)) {
        QA-Stage ('synthetic-' + $year + '-input-start')
        $settings.Range('B4').Value2 = [double]$year
        $homeSheet.Range('B4').Value2 = [double]$year
        $homeSheet.Range('B11').Value2 = [double]$year
        $homeSheet.Range('B12').Value2 = 7000000.0
        # Do not overwrite the calculated salary income or deduction total.
        $homeSheet.Range('B15').Value2 = 285800.0
        $homeSheet.Range('B16').Value2 = 1000000.0
        # Paid premiums drive the auto-calculated insurance deduction.
        $homeSheet.Range('B25').Value2 = 'なし'
        if ([string]$homeSheet.Range('B26').Formula -notlike '*B28*') {
            throw 'The automatic eligibility display formula was overwritten'
        }
        $homeSheet.Range('D22').Value2 = '該当なし'
        $homeSheet.Range('D24').Value2 = '確定申告'
        QA-Stage ('synthetic-' + $year + '-recalculate-start')
        $excel.Run('TaxLawUpdater.RecalculateCase')
        QA-Stage ('synthetic-' + $year + '-recalculate-done')
        # If the synthetic fixture is inconsistent, log only deterministic
        # synthetic values. Never bypass the taxpayer input consistency gate.
        if ([string]$homeSheet.Range('B28').Value2 -ne '正常') {
            $engineSheet = $book.Worksheets.Item('ふるさと納税限度額計算')
            $familySheet = $book.Worksheets.Item('追加人的控除')
            $fields = @('B12','B13','B14','B15','B16','B17','B18',
                        'B19','B20','B21','B22','B23','B24','B25','B26',
                        'D11','D12','D13','D14','D15','D16','D17','D18',
                        'D19','D20','D21','D22','D23','D24','D25')
            $pairs = @($fields | ForEach-Object {
                $_ + '=' + [string]$homeSheet.Range($_).Value2
            })
            $reference = @('F15','F24','F25','F38','D15') | ForEach-Object {
                $_ + '=' + [string]$engineSheet.Range($_).Value2
            }
            Write-Output ('SYNTHETIC_ONLY_INPUT_DIAGNOSTIC year=' + $year +
                ' fields=' + ($pairs -join ';') +
                ' engine=' + ($reference -join ';') +
                ' family_C12=' + [string]$familySheet.Range('C12').Value2 +
                ' status=' + [string]$homeSheet.Range('B28').Value2)
        }
        Assert-Value $homeSheet.Range('B28').Value2 '正常' "$year status"
        Assert-Value $homeSheet.Range('D8').Value2 374500 "$year resident income levy"
        Assert-Value $homeSheet.Range('B13').Value2 5200000 "$year computed salary income"
        if ($year -eq 2025) {
            # Independently pinned 2025 NTA Fifth Table rows, not values
            # copied from the workbook. These boundary observations were
            # missing from the Excel COM suite, although Python had fixtures.
            QA-Stage 'nta-2025-salary-boundaries-start'
            $fifthTable2025 = @(
                @{ Gross=650999; Expected=0 },
                @{ Gross=651000; Expected=1000 },
                @{ Gross=1899999; Expected=1249999 },
                @{ Gross=1900000; Expected=1250000 },
                @{ Gross=1903999; Expected=1250000 },
                @{ Gross=1904000; Expected=1252800 },
                @{ Gross=3599999; Expected=2437200 },
                @{ Gross=3600000; Expected=2440000 },
                @{ Gross=3600001; Expected=2440000 },
                @{ Gross=4390000; Expected=3070400 },
                @{ Gross=6599999; Expected=4836800 },
                @{ Gross=6600000; Expected=4840000 },
                @{ Gross=8500000; Expected=6550000 },
                @{ Gross=8500001; Expected=6550001 }
            )
            foreach ($sample in $fifthTable2025) {
                $homeSheet.Range('B12').Value2 = [double]$sample.Gross
                if ($sample.Gross -gt 8500000) {
                    $sourceAudit.Range('B50').Value2 = '2025 双方非該当を確認'
                }
                $excel.Run('TaxLawUpdater.RecalculateCase')
                Assert-Value $homeSheet.Range('B13').Value2 $sample.Expected ('NTA 2025 salary ' + $sample.Gross)
            }
            $sourceAudit.Range('B50').Value2 = '未確認'
            QA-Stage 'nta-2025-salary-boundaries-pass'
            $homeSheet.Range('B12').Value2 = 7000000.0
            $excel.Run('TaxLawUpdater.RecalculateCase')
        }
        if ($year -eq 2026) {
            # Published R8 source form sample: ¥5m salary -> ¥3.56m income.
            $homeSheet.Range('B12').Value2 = 5000000
            $excel.Run('TaxLawUpdater.RecalculateCase')
            Assert-Value $homeSheet.Range('B13').Value2 3560000 '2026 salary table example'
            # Primary source: NTA No.1410, special 2026 income bands.
            # Exercise the real Excel B13 formula on the disposable copy,
            # including both sides of each statutory boundary.
            $specialSalary2026 = @(
                @{ Gross=690999; Expected=0 }, @{ Gross=691000; Expected=0 },
                @{ Gross=740999; Expected=0 }, @{ Gross=741000; Expected=1000 },
                @{ Gross=2190999; Expected=1450999 },
                @{ Gross=2191000; Expected=1451000 },
                @{ Gross=2192999; Expected=1451000 },
                @{ Gross=2193000; Expected=1453000 },
                @{ Gross=2195999; Expected=1453000 },
                @{ Gross=2196000; Expected=1456000 },
                @{ Gross=2199999; Expected=1456000 },
                @{ Gross=2200000; Expected=1460000 },
                @{ Gross=2200001; Expected=1460000 },
                @{ Gross=3599999; Expected=2437200 },
                @{ Gross=3600000; Expected=2440000 },
                @{ Gross=3600001; Expected=2440000 },
                @{ Gross=4390000; Expected=3070400 },
                @{ Gross=6599999; Expected=4836800 },
                @{ Gross=6600000; Expected=4840000 },
                @{ Gross=8500000; Expected=6550000 },
                @{ Gross=8500001; Expected=6550001 }
            )
            foreach($sample in $specialSalary2026) {
                $homeSheet.Range('B12').Value2 = [double]$sample.Gross
                if ($sample.Gross -gt 8500000) {
                    $sourceAudit.Range('B50').Value2 = '2026 双方非該当を確認'
                }
                $excel.Run('TaxLawUpdater.RecalculateCase')
                Assert-Value $homeSheet.Range('B13').Value2 $sample.Expected ('NTA 2026 salary '+ $sample.Gross)
            }
            $sourceAudit.Range('B50').Value2 = '未確認'
            QA-Stage 'nta-2026-salary-boundaries-pass'
            $homeSheet.Range('B12').Value2 = 7000000
            $excel.Run('TaxLawUpdater.RecalculateCase')
        }
        Assert-Value $homeSheet.Range('B14').Value2 $(if ($year -eq 2025) { 1630000 } else { 1670000 }) "$year computed total deductions"
        Assert-Value $homeSheet.Range('B8').Value2 109000 "$year donation estimate"
        # Compare the REAL Excel COM result against an independent
        # year-end salary-only statutory Python oracle, not a copied
        # workbook formula or a resident-tax decision notice.
        $confirmed = @{}
        foreach($condition in @('year_end_adjusted','one_salary_source',
            'no_other_income','no_unmodelled_deductions','no_tax_credits',
            'no_salary_income_adjustment','nta_fifth_table_rechecked',
            'family_eligibility_confirmed','resident_municipality_confirmed',
            'donation_filing_method_confirmed','no_post_adjustment_changes')) {
            $confirmed[$condition] = $true
        }
        $syntheticSlip = [ordered]@{
            year = [int]$year
            confirmations = $confirmed
            family = @{
                spouse='none'; general=0; special=0; elderly=0
                cohabiting_elderly=0; under16=0
            }
            source = @{
                salary_gross=7000000; salary_reference=5200000
                deductions_reference=$(if ($year -eq 2025) {1630000} else {1670000})
                income_tax_withheld=$(if ($year -eq 2025) {292500} else {284300})
                social_insurance=1000000
            }
            workbook = @{
                year=[int]$year
                donation_limit=[int][double]$homeSheet.Range('B8').Value2
                resident_income_levy=[int][double]$homeSheet.Range('D8').Value2
            }
            municipality='designated'
        }
        $tempOracleInput = Join-Path $env:RUNNER_TEMP ('furusato_independent_salary_only_'+$year+'_'+[guid]::NewGuid().ToString('N')+'.json')
        try {
            $caseJson = ConvertTo-Json -InputObject @($syntheticSlip) -Depth 10
            [IO.File]::WriteAllText($tempOracleInput,$caseJson,[Text.UTF8Encoding]::new($false))
            & python .\tools\reconcile_salary_only_from_slip.py --input $tempOracleInput --min-cases 1
            if ($LASTEXITCODE -ne 0) {
                throw ('Independent salary-only statutory reconciliation differs from Excel COM in year '+$year)
            }
        } finally {
            if (Test-Path -LiteralPath $tempOracleInput) {
                Remove-Item -LiteralPath $tempOracleInput -Force
            }
        }
        QA-Stage ('salary-only-withholding-independent-compare-'+$year+'-pass')
    }
    QA-Stage 'salary-only-municipal-rounding-start'
    $municipalRoundingSheet = $book.Worksheets.Item('住民税再計算')
    foreach ($taxYear in @(2025, 2026)) {
        $settings.Range('B4').Value2 = [double]$taxYear
        $homeSheet.Range('B4').Value2 = [double]$taxYear
        $homeSheet.Range('B11').Value2 = [double]$taxYear
        $homeSheet.Range('B12').Value2 = 7000000.0
        $homeSheet.Range('B19:B24').ClearContents()
        $homeSheet.Range('D24').Value2 = 'ワンストップ'
        foreach ($municipalCase in @(
            @{Social=999000; Pooled=374600; Standard=374500; Designated=374500},
            @{Social=4723000; Pooled=2300; Standard=2300; Designated=2200}
        )) {
            # Separate assessed shares and pooled comparison come from
            # different formulas in the same real workbook.
            $homeSheet.Range('B16').Value2 = [double]$municipalCase.Social
            $withholding = if ($municipalCase.Social -eq 4723000) { '0' }
                elseif ($taxYear -eq 2025) { '292700' } else { '284500' }
            $homeSheet.Range('B15').Formula = $withholding
            foreach ($jurisdiction in @(
                @{Label='標準市町村'; Expected=$municipalCase.Standard},
                @{Label='標準指定都市'; Expected=$municipalCase.Designated}
            )) {
                $homeSheet.Range('D51').Value2 = $jurisdiction.Label
                $excel.Run('TaxLawUpdater.RecalculateCase')
                Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Municipal assessment status '+$taxYear)
                Assert-Value $homeSheet.Range('D8').Value2 $jurisdiction.Expected ('Municipal assessed levy '+$taxYear+' '+$jurisdiction.Label)
                Assert-Value $municipalRoundingSheet.Range('B35').Value2 $municipalCase.Pooled ('Pooled comparator levy '+$taxYear)
            }
        }
        $homeSheet.Range('D51').Value2 = '条例差・不明'
        $excel.Run('TaxLawUpdater.RecalculateCase')
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-036*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '' -or
            [string]$homeSheet.Range('D8').Value2 -ne '') {
            throw ('Unknown ordinary municipal tax regime escaped HOLD '+$taxYear)
        }
        $homeSheet.Range('D51').Value2 = '標準市町村'
        $homeSheet.Range('B12').Value2 = 20000001.0
        $excel.Run('TaxLawUpdater.RecalculateCase')
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-037*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '' -or
            [string]$homeSheet.Range('D8').Value2 -ne '') {
            throw ('Salary above year-end-adjustment limit escaped HOLD '+$taxYear)
        }
    }
    QA-Stage 'salary-only-municipal-rounding-pass'
    # This is the first real-Excel COM versus independent Python comparison
    # WITH actual life and earthquake premiums. Only synthetic input is used.
    QA-Stage 'insurance-cross-tax-independent-compare-start'
    foreach ($scenario in @(
        @{
            Year=2025; Under16=0; LifePaid=50000; PensionPaid=50000
            EarthPaid=10902; LifeReference=65000; EarthReference=10902
            DeductionTotal=1705902; NationalWithheld=276900
            ResidentLevy=368500; DonationReference=107000
            EligibleUnder23=$false
        },
        @{
            Year=2026; Under16=1; LifePaid=120000; PensionPaid=0
            EarthPaid=0; LifeReference=60000; EarthReference=0
            DeductionTotal=1730000; NationalWithheld=272000
            ResidentLevy=371600; DonationReference=108000
            EligibleUnder23=$true
        }
    )) {
        $settings.Range('B4').Value2 = [double]$scenario.Year
        $homeSheet.Range('B4').Value2 = [double]$scenario.Year
        $homeSheet.Range('B11').Value2 = [double]$scenario.Year
        $homeSheet.Range('B12').Value2 = 7000000.0
        # Withholding on the actual synthetic insurance case differs from
        # the base salary-only sample. Do not carry a stale G08 value into
        # the source-consistency gate.
        $homeSheet.Range('B15').Value2 = [double]$scenario.NationalWithheld
        $homeSheet.Range('B16').Value2 = 1000000.0
        $homeSheet.Range('B19:B24').ClearContents()
        $homeSheet.Range('D23').ClearContents()
        $homeSheet.Range('B19').Value2 = [double]$scenario.LifePaid
        $homeSheet.Range('B21').Value2 = [double]$scenario.PensionPaid
        $homeSheet.Range('B24').Value2 = [double]$scenario.EarthPaid
        $homeSheet.Range('B25').Value2 = $(if ($scenario.EligibleUnder23) { 'あり' } else { 'なし' })
        # This fixture is specifically for the one-stop calculation path.
        # With the return-filing path Excel deliberately HOLDs cases
        # requiring a separate national-tax donation-difference review.
        $homeSheet.Range('D24').Value2 = 'ワンストップ'
        if ($scenario.Under16 -gt 0) {
            $homeSheet.Range('D23').Value2 = [double]$scenario.Under16
        }
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B17').Value2 $scenario.LifeReference ('Real Excel life deduction '+$scenario.Year)
        Assert-Value $homeSheet.Range('B18').Value2 $scenario.EarthReference ('Real Excel earthquake deduction '+$scenario.Year)
        Assert-Value $homeSheet.Range('B14').Value2 $scenario.DeductionTotal ('Real Excel national deduction total '+$scenario.Year)
        if ([string]$homeSheet.Range('B28').Value2 -ne '正常') {
            # Synthetic-only diagnostic. This is not taxpayer data.
            throw ('Synthetic insurance case HOLD '+$scenario.Year+
                ' reason='+[string]$homeSheet.Range('B28').Value2+
                ' eligibility='+[string]$homeSheet.Range('B26').Value2)
        }
        Assert-Value $homeSheet.Range('D8').Value2 $scenario.ResidentLevy ('Real Excel resident levy '+$scenario.Year)
        Assert-Value $homeSheet.Range('B8').Value2 $scenario.DonationReference ('Real Excel donation reference '+$scenario.Year)
        Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Real Excel insurance case status '+$scenario.Year)
        $conf = @{}
        foreach ($flag in @('year_end_adjusted','one_salary_source',
            'no_other_income','no_unmodelled_deductions','no_tax_credits',
            'no_salary_income_adjustment','nta_fifth_table_rechecked',
            'family_eligibility_confirmed','resident_municipality_confirmed',
            'donation_filing_method_confirmed','no_post_adjustment_changes')) {
            $conf[$flag]=$true
        }
        $insurance = @{
            new_life=[int]$scenario.LifePaid; old_life=0; care=0
            new_pension=[int]$scenario.PensionPaid; old_pension=0
            earthquake=[int]$scenario.EarthPaid; old_long=0
            life_reference=[int]$scenario.LifeReference
            earthquake_reference=[int]$scenario.EarthReference
            distinct_earthquake_contracts_confirmed=$true
            no_2026_under23_life_exception_confirmed=(-not $scenario.EligibleUnder23)
        }
        if ($scenario.Year -eq 2026) {
            $insurance.verified_2026_under23_dependent=$true
        }
        $comparison = @{
            year=[int]$scenario.Year
            confirmations=$conf
            family=@{
                spouse='none'; general=0; special=0; elderly=0
                cohabiting_elderly=0; under16=[int]$scenario.Under16
            }
            source=@{
                salary_gross=7000000; salary_reference=5200000
                deductions_reference=[int]$scenario.DeductionTotal
                income_tax_withheld=[int]$scenario.NationalWithheld
                social_insurance=1000000
            }
            insurance=$insurance
            workbook=@{
                year=[int]$scenario.Year
                donation_limit=[int][double]$homeSheet.Range('B8').Value2
                resident_income_levy=[int][double]$homeSheet.Range('D8').Value2
            }
            municipality='designated'
        }
        $privateFixture = Join-Path $env:RUNNER_TEMP (
            'furusato_synthetic_insurance_'+$scenario.Year+'_'+[guid]::NewGuid().ToString('N')+'.json')
        try {
            [IO.File]::WriteAllText($privateFixture,
                (ConvertTo-Json -InputObject @($comparison) -Depth 10),
                [Text.UTF8Encoding]::new($false))
            & python .\tools\reconcile_salary_only_from_slip.py --input $privateFixture --min-cases 1
            if ($LASTEXITCODE -ne 0) {
                throw ('Actual Excel differs from independent insurance oracle for '+$scenario.Year)
            }
        } finally {
            Remove-Item -LiteralPath $privateFixture -Force -ErrorAction SilentlyContinue
        }
        QA-Stage ('insurance-cross-tax-independent-compare-'+$scenario.Year+'-pass')
    }
    # Restoring the original salary-only case prevents test contamination.
    $homeSheet.Range('B19:B24').ClearContents()
    $homeSheet.Range('D23').ClearContents()
    $homeSheet.Range('B25').Value2='なし'
    $homeSheet.Range('D24').Value2='確定申告'
    $homeSheet.Range('B15').Value2=285800.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'synthetic-years-pass'
    # NTA No.1411 rounds the >8.5m child-related income adjustment
    # UP to the next whole yen, not to the nearest integer, and caps it.
    # Compare each observed Excel salary result against the control result
    # with the same gross salary and no eligible-under-23 flag.
    QA-Stage 'under23-salary-adjustment-yen-boundaries-start'
    $childCases = @(
        @{ Gross=8500000.0; Expected=0.0 },
        @{ Gross=8500001.0; Expected=1.0 },
        @{ Gross=8500009.0; Expected=1.0 },
        @{ Gross=8500010.0; Expected=1.0 },
        @{ Gross=8500011.0; Expected=2.0 },
        @{ Gross=9000001.0; Expected=50001.0 },
        @{ Gross=9999999.0; Expected=150000.0 },
        @{ Gross=10000001.0; Expected=150000.0 }
    )
    $sourceAdjustmentSheet = $book.Worksheets.Item('例外・分離課税')
    $oldRefSalaryIncome = $sourceAdjustmentSheet.Range('B15').Value2
    $oldAdjustmentReference = $sourceAdjustmentSheet.Range('B13').Value2
    $sourceAdjustmentSheet.Range('B15,B13').ClearContents()
    foreach ($taxYear in @(2025, 2026)) {
        $settings.Range('B4').Value2 = [double]$taxYear
        $homeSheet.Range('B4').Value2 = [double]$taxYear
        $homeSheet.Range('B11').Value2 = [double]$taxYear
        foreach ($sample in $childCases) {
            $homeSheet.Range('B12').Value2 = [double]$sample.Gross
            $homeSheet.Range('B25').Value2 = 'なし'
            $sourceAdjustmentSheet.Range('B50').Value2 = '未確認'
            $excel.Run('TaxLawUpdater.RecalculateCase')
            if ($sample.Gross -gt 8500000) {
                Assert-Value ([string]$homeSheet.Range('B13').Value2) '' 'Unconfirmed high-income salary stays blank'
                $sourceAdjustmentSheet.Range('B50').Value2 = ([string]$taxYear + ' 双方非該当を確認')
                $excel.Run('TaxLawUpdater.RecalculateCase')
            }
            $without = [double]$homeSheet.Range('B13').Value2
            Assert-Value $without ($sample.Gross - 1950000.0) 'Confirmed non-applicability salary baseline'
            $homeSheet.Range('B25').Value2 = 'あり'
            $sourceAdjustmentSheet.Range('B50').Value2 = '未確認'
            $excel.Run('TaxLawUpdater.RecalculateCase')
            $with = [double]$homeSheet.Range('B13').Value2
            $observed = $without - $with
            Assert-Value $observed $sample.Expected ('Rounded under23 adjustment ' + $taxYear + '/' + $sample.Gross)
            Assert-Value $with ([math]::Floor($with)) ('Integer salary income ' + $taxYear + '/' + $sample.Gross)
        }
    }
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B25').Value2 = 'なし'
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    if ($null -ne $oldRefSalaryIncome -and [string]$oldRefSalaryIncome -ne '') {
        $sourceAdjustmentSheet.Range('B15').Value2 = [double]$oldRefSalaryIncome
    }
    if ($null -ne $oldAdjustmentReference -and [string]$oldAdjustmentReference -ne '') {
        $sourceAdjustmentSheet.Range('B13').Value2 = [double]$oldAdjustmentReference
    }
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B13').Value2 5200000 'Under23 salary rounding baseline restored'
    QA-Stage 'under23-salary-adjustment-yen-boundaries-pass'
    # Regression: certified source subtotals are not invalid just because a
    # simplified entry screen omits special-dependent deduction components.
    # All values below are synthetic and must never contain taxpayer data.
    QA-Stage 'withholding-source-values-start'
    $sourceExtra = $book.Worksheets.Item('例外・分離課税')
    $homeSheet.Range('B12').Value2 = 5100000.0
    $homeSheet.Range('B15').Value2 = 0.0
    $homeSheet.Range('B16').Value2 = 1500000.0
    $sourceExtra.Range('B14').Value2 = 3800000.0
    $sourceExtra.Range('B15').Value2 = 3550000.0
    $sourceExtra.Range('B16').Value2 = 46000.0
    $sourceExtra.Range('B17').Value2 = 17000.0
    foreach ($cell in @('B25', 'D22', 'D24')) {
        $homeSheet.Range($cell).ClearContents()
    }
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B13').Value2 3550000 'Source salary income preferred'
    Assert-Value $homeSheet.Range('B14').Value2 $homeSheet.Range('B31').Value2 'Recalculated total is used, not historical slip total'
    Assert-Value $homeSheet.Range('D31').Value2 3800000 'Original deduction source total remains visible'
    Assert-Value $homeSheet.Range('B17').Value2 46000 'Source life deduction preferred'
    Assert-Value $homeSheet.Range('B18').Value2 17000 'Source earthquake deduction preferred'
    Assert-Value $homeSheet.Range('B25').Value2 'なし' 'Blank dependent indicator normalized'
    Assert-Value $homeSheet.Range('B26').Value2 '追加確認' 'Unreconciled reference requires check'
    Assert-Value $homeSheet.Range('D22').Value2 '該当なし' 'Blank personal allowance normalized'
    Assert-Value $homeSheet.Range('D24').Value2 'ワンストップ' 'Blank filing mode normalized'
    if ([string]$homeSheet.Range('B28').Value2 -eq 'エラー：金額・人数・控除の内訳を源泉徴収票と照合してください') {
        throw 'Withholding source references were incorrectly rejected as invalid fields'
    }
    $sourceExtra.Range('B14:B17').ClearContents()
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $homeSheet.Range('D24').Value2 = '確定申告'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Synthetic input restored'
    QA-Stage 'withholding-source-values-pass'
    # Actual Excel recalculation: ordinary pension and miscellaneous income
    # use the native salary+other income engine; no notice/manual tax rate.
    $extraSheet = $book.Worksheets.Item('例外・分離課税')
    $whtSheet = $book.Worksheets.Item('源泉徴収票入力')
    $engineSheet = $book.Worksheets.Item('ふるさと納税限度額計算')
    $residentSheet = $book.Worksheets.Item('住民税再計算')
    QA-Stage 'other-income-start'
    $baseTaxable = [double]$engineSheet.Range('J12').Value2
    $baseResident = [double]$residentSheet.Range('B6').Value2
    $extraSheet.Range('B5').Value2 = 2000000.0
    $extraSheet.Range('B6').Value2 = '65歳以上'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $extraSheet.Range('B7').Value2 900000 'Pension income aged 65 plus'
    Assert-Value $extraSheet.Range('B29').Value2 100000 'Salary and pension adjustment'
    Assert-Value $extraSheet.Range('B28').Value2 800000 'Additional income net'
    Assert-Value $engineSheet.Range('J12').Value2 ($baseTaxable + 800000) 'Taxable income includes pension'
    Assert-Value $whtSheet.Range('B11').Value2 800000 'Source income link'
    Assert-Value $residentSheet.Range('B6').Value2 ($baseResident + 800000) 'Resident income includes pension'
    Assert-Value $extraSheet.Range('B22').Value2 $residentSheet.Range('B21').Value2 'Income tax rate auto'
    $extraSheet.Range('B5').ClearContents()
    $extraSheet.Range('B6').ClearContents()
    $extraSheet.Range('B8').Value2 = 300000.0
    $extraSheet.Range('B9').Value2 = 100000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $extraSheet.Range('B28').Value2 200000 'Business miscellaneous net income'
    Assert-Value $engineSheet.Range('J12').Value2 ($baseTaxable + 200000) 'Taxable income includes miscellaneous'
    $extraSheet.Range('B8:B9').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $regularLevy = [double]$residentSheet.Range('B16').Value2
    $regularLimit = [double]$residentSheet.Range('B19').Value2
    # Missing classification remains blocked.
    $extraSheet.Range('B24').Value2 = 1000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Unclassified split income was accepted'
    }
    $extraSheet.Range('B25').Value2 = '上場株式'
    Assert-Value $extraSheet.Range('B4').Value2 '分離課税' 'Split case classification auto'
    $extraSheet.Range('B33').Value2 = 'なし'
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('D24').Value2 '確定申告' 'Split income uses tax return'
    Assert-Value $extraSheet.Range('B27').Value2 50000 'Listed shares resident tax 1m'
    Assert-Value $residentSheet.Range('B16').Value2 ($regularLevy+50000) 'Split tax included in resident income levy'
    Assert-Value $residentSheet.Range('B19').Value2 ($regularLimit+10000) 'Split special credit ceiling'
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-016*') { throw 'Legacy input escaped HOLD: Ordinary listed shares declared split case' }
    foreach ($cell in 'B16','B17','B18') {
        Assert-Value ([string]$book.Worksheets.Item('計算根拠').Range($cell).Value2) '' "Legacy split breakdown $cell suppressed during HOLD"
    }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Legacy split input must hide donation amount'
    $extraSheet.Range('B24').Value2 = 500000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $extraSheet.Range('B27').Value2 25000 'Screenshot listed shares 500k resident levy'
    Assert-Value $residentSheet.Range('B16').Value2 ($regularLevy+25000) 'Screenshot total resident levy'
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-016*') { throw 'Legacy input escaped HOLD: Screenshot mixed salary plus stocks' }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Legacy split input must hide donation amount'
    $extraSheet.Range('B25').Value2 = '土地建物短期'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $extraSheet.Range('B27').Value2 45000 'Standard short land resident levy'
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-016*') { throw 'Legacy input escaped HOLD: Standard short land tax case' }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Legacy split input must hide donation amount'
    $extraSheet.Range('B33').Value2 = 'あり'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Special rate or carryforward mistakenly accepted'
    }
    $extraSheet.Range('B33').Value2 = 'なし'
    $extraSheet.Range('B25').Value2 = 'その他'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Unsupported split tax classification mistakenly accepted'
    }
    $extraSheet.Range('B24:B25').ClearContents()
    $extraSheet.Range('B25').Value2 = 'なし'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $extraSheet.Range('B4').Value2 '通常' 'Normal case category restored automatically'
    # Gross income 5.2m, certified non-donation deductions 5.1m:
    # ordinary taxable 100k, split taxable 20m. On a 200k donation
    # the first 100k is deducted from ordinary income, 98k from stock gains.
    QA-Stage 'split-donation-overflow-start'
    $allocation = $book.Worksheets.Item('分離課税寄附控除')
    $homeSheet.Range('D25').Value2 = 5100000.0
    $extraSheet.Range('B24').Value2 = 20000000.0
    $extraSheet.Range('B25').Value2 = '上場株式'
    $extraSheet.Range('B33').Value2 = 'なし'
    $extraSheet.Range('B36').Value2 = 20000000.0
    $homeSheet.Range('B33:B36').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-016*') { throw 'Legacy input escaped HOLD: Ordinary plus split supported' }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Legacy split input must hide donation amount'
    Assert-Value $allocation.Range('B2').Value2 100000 'Ordinary taxable income before donation'
    Assert-Value $allocation.Range('B3').Value2 20000000 'Split taxable income before donation'
    Assert-Value $allocation.Range('F50').Value2 198000 '200k donation deduction'
    Assert-Value $allocation.Range('G50').Value2 0 'Ordinary tax fully eliminated by donation'
    Assert-Value $allocation.Range('H50').Value2 19902000 'Remaining split taxable after spillover'
    Assert-Value $allocation.Range('Q50').Value2 98000 'Donated deduction allocated to split income'
    Assert-Value $allocation.Range('I50').Value2 2985300 'After-donation income tax'
    if ([double]$allocation.Range('J50').Value2 -lt 20113 -or
        [double]$allocation.Range('J50').Value2 -gt 20115) {
        throw 'Income tax delta is missing split-income reduction'
    }
    $candidate = [double]$allocation.Range('B46').Value2
    if ($candidate -lt 2000 -or $candidate -ge 300000) {
        throw "Donation ceiling is outside validated synthetic range: $candidate"
    }
    Assert-Value ([string]$homeSheet.Range('B8').Value2) '' 'Legacy split solver must not publish a donation limit'
    Assert-Value $homeSheet.Range('B26').Value2 '追加確認' 'Legacy mixed case requires migration'
    $homeSheet.Range('D25').ClearContents()
    $extraSheet.Range('B24:B25').ClearContents()
    $extraSheet.Range('B25').Value2 = 'なし'
    $extraSheet.Range('B36').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Ordinary case restored'
    QA-Stage 'split-donation-overflow-pass'
    $extraSheet.Range('B20').Value2 = 'REQUIRES_REVIEW'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Unverified PDF was allowed to show a donation limit'
    }
    $extraSheet.Range('B20').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $engineSheet.Range('J12').Value2 $baseTaxable 'Ordinary additional income reset'
    Assert-Value $homeSheet.Range('B26').Value2 '計算可能' 'Supported case automatically accepted'
    QA-Stage 'auto-eligibility-verdict-start'
    $extraSheet.Range('B21').Value2 = 12000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Unsupported old long-term insurance was accepted without computation'
    }
    Assert-Value $homeSheet.Range('B26').Value2 '追加確認' 'Unmodeled deduction automatically flagged'
    $extraSheet.Range('B21').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B26').Value2 '計算可能' 'Automatic eligibility restores after correcting input'
    QA-Stage 'auto-eligibility-verdict-pass'
    QA-Stage 'other-income-regressions-pass'
    # A spouse deduction is conditional on the recipient's own total income.
    # Adding business income must change F38 AND the computed deduction
    # total, not leave the slip's earlier total frozen. Synthetic only.
    QA-Stage 'spouse-own-income-reassessment-start'
    $homeSheet.Range('D17').Value2 = 0.0
    $extraSheet.Range('B12').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $spouseBefore = [double]$engineSheet.Range('F38').Value2
    $autoBefore = [double]$homeSheet.Range('B31').Value2
    if ($spouseBefore -le 0) {
        throw 'Zero-income ordinary spouse was not deductible before extra income'
    }
    $extraSheet.Range('B12').Value2 = 6000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    $spouseAfter = [double]$engineSheet.Range('F38').Value2
    if ($spouseAfter -ge $spouseBefore) {
        throw 'Spouse deduction did not decline when taxpayer income exceeded upper limit'
    }
    $autoAfter = [double]$homeSheet.Range('B31').Value2
    if ($autoAfter -eq $autoBefore) {
        throw 'Computed deduction total ignored spouse and additional-income change'
    }
    Assert-Value $homeSheet.Range('B14').Value2 $autoAfter 'Applied total auto-recalculated after spouse threshold'
    $extraSheet.Range('B12').ClearContents()
    $homeSheet.Range('D17').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'spouse-own-income-reassessment-pass'
    # Mortgage tax credit is routine input. Check the resident-tax credit and
    # every missing/unsupported branch against *real* Excel formula evaluation.
    QA-Stage 'mortgage-normal-start'
    # This legacy zero-national-credit fixture checks routine one-stop
    # housing transfer, not an income-tax return whose applied national
    # housing amount would need to reconcile to pre-donation income tax.
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $homeSheet.Range('B33').Value2 = 0.0
    $homeSheet.Range('B34').Value2 = 50000.0
    $homeSheet.Range('B35').Value2 = 2024.0
    $homeSheet.Range('B36').Value2 = 1.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B38').Value2 50000.0 'Mortgage resident credit 2024'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Mortgage ordinary case'
    $homeSheet.Range('B33').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Missing mortgage applied tax credit incorrectly passed'
    }
    $homeSheet.Range('B33').Value2 = 0.0
    $homeSheet.Range('B35').Value2 = 2021.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Unverified old mortgage occupancy year incorrectly passed'
    }
    $homeSheet.Range('B35').Value2 = 2024.0
    $homeSheet.Range('B36').Value2 = 2.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Multiple mortgage credits incorrectly passed'
    }
    $homeSheet.Range('B36').Value2 = 1.0
    $homeSheet.Range('B33').Value2 = 70000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Applied mortgage credit exceeding possible amount passed'
    }
    $homeSheet.Range('B33:B36').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Mortgage case reset'
    QA-Stage 'mortgage-regressions-pass'
    # Independent statutory resident-mortgage tests for the 2025/2026
    # national basic deduction increase and non-salary ordinary income.
    # No customer data; the isolated Excel state is restored afterward.
    QA-Stage 'mortgage-2025-2026-basic-delta-start'
    $homeSheet.Range('D25').Value2 = 5000000.0
    $homeSheet.Range('B33').Value2 = 0.0
    $homeSheet.Range('B34').Value2 = 150000.0
    $homeSheet.Range('B35').Value2 = 2024.0
    $homeSheet.Range('B36').Value2 = 1.0
    foreach ($case in @(
        @{ Year=2025; Basic=630000; Credit=17500 },
        @{ Year=2026; Basic=670000; Credit=19500 }
    )) {
        $settings.Range('B4').Value2 = [double]$case.Year
        $homeSheet.Range('B4').Value2 = [double]$case.Year
        $homeSheet.Range('B11').Value2 = [double]$case.Year
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B13').Value2 5200000 ('Housing salary '+$case.Year)
        Assert-Value $engineSheet.Range('F15').Value2 $case.Basic ('Housing basic '+$case.Year)
        Assert-Value $engineSheet.Range('J12').Value2 200000 ('Housing taxable '+$case.Year)
        Assert-Value $homeSheet.Range('B38').Value2 $case.Credit ('Housing basic delta '+$case.Year)
    }
    $extraSheet.Range('B8').Value2 = 500000.0
    $extraSheet.Range('B9').Value2 = 0.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $engineSheet.Range('J12').Value2 700000 'Housing ordinary extra-income taxable total'
    Assert-Value $homeSheet.Range('B38').Value2 44500 'Housing with ordinary extra income'
    $homeSheet.Range('B35').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B38').Value2 35000 'Housing 2026 occupancy ordinary 5% base'
    if ([string]$homeSheet.Range('D24').Value2 -eq 'ワンストップ') {
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-033*') {
            throw 'First-year mortgage incorrectly accepted one-stop filing'
        }
    }
    $homeSheet.Range('B35').Value2 = 2022.0
    $mortgageHint = [string]$homeSheet.Range('D35').Validation.InputMessage
    if ($mortgageHint -notlike '*消費税10%*' -or
        $mortgageHint -notlike '*2020/10*' -or
        $mortgageHint -notlike '*2021/11*') {
        throw '2022 mortgage guidance missing legal contract and VAT checks'
    }
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-028*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '' -or
        [string]$homeSheet.Range('B38').Value2 -ne '') {
        throw '2022 unverified mortgage class escaped HOLD'
    }
    $homeSheet.Range('D35').Value2 = '通常5%確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B38').Value2 44500 '2022 ordinary 5-percent mortgage class'
    if ([string]$homeSheet.Range('B28').Value2 -like 'SAFE-TAX-028*') {
        throw '2022 verified 5-percent class still marked unverified'
    }
    $homeSheet.Range('D35').Value2 = '経過措置7%確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B38').Value2 62300 '2022 eligible 7-percent transition'
    if ([string]$homeSheet.Range('B28').Value2 -like 'SAFE-TAX-028*') {
        throw '2022 verified 7-percent class still marked unverified'
    }
    # High-income synthetic boundary scenarios: verify 2022 statutory caps
    # against *actual* Excel formula evaluations; no real taxpayer data.
    QA-Stage 'mortgage-2022-cap-ceilings-start'
    $extraSheet.Range('B8').Value2 = 4500000.0
    $homeSheet.Range('B34').Value2 = 1000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([double]$engineSheet.Range('J12').Value2 -lt 3000000) {
        throw 'Mortgage 2022 synthetic ceiling test is below intended taxable base'
    }
    Assert-Value $homeSheet.Range('B38').Value2 136500 '2022 verified 7-percent resident ceiling'
    $homeSheet.Range('D35').Value2 = '通常5%確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B38').Value2 97500 '2022 verified 5-percent resident ceiling'
    # Actual Excel statutory rounding immediately BELOW and AT both 2022
    # resident-tax mortgage caps; independently compute national taxable
    # base and the national basic-deduction transition for each tax year.
    QA-Stage 'mortgage-2022-cap-rounding-boundaries-start'
    foreach ($edge in @(
        @{ Year=2025; ExtraBelow=1649000.0; ExtraAt=1650000.0; Basic=580000.0 },
        @{ Year=2026; ExtraBelow=1609000.0; ExtraAt=1610000.0; Basic=620000.0 }
    )) {
        $settings.Range('B4').Value2 = [double]$edge.Year
        $homeSheet.Range('B4').Value2 = [double]$edge.Year
        $homeSheet.Range('B11').Value2 = [double]$edge.Year
        foreach ($row in @(
            @{ Extra=[double]$edge.ExtraBelow; TaxableBase=1949000.0; Five=97450.0; Seven=136430.0 },
            @{ Extra=[double]$edge.ExtraAt; TaxableBase=1950000.0; Five=97500.0; Seven=136500.0 }
        )) {
            $extraSheet.Range('B8').Value2 = [double]$row.Extra
            $homeSheet.Range('D35').Value2 = '経過措置7%確認'
            $excel.Run('TaxLawUpdater.RecalculateCase')
            Assert-Value $engineSheet.Range('F15').Value2 $edge.Basic ('Basic deduction '+$edge.Year)
            $base = [double]$engineSheet.Range('J12').Value2 + [double]$engineSheet.Range('F15').Value2 - 480000.0
            Assert-Value $base $row.TaxableBase ('Housing transitional taxable base '+$edge.Year)
            Assert-Value $homeSheet.Range('B38').Value2 $row.Seven ('Housing 7-percent rounding '+$edge.Year)
            $homeSheet.Range('D35').Value2 = '通常5%確認'
            $excel.Run('TaxLawUpdater.RecalculateCase')
            Assert-Value $homeSheet.Range('B38').Value2 $row.Five ('Housing 5-percent rounding '+$edge.Year)
        }
    }
    # A paste can bypass the Excel drop-down validation; an unrecognised
    # textual confirmation must still fail closed in the tax formula.
    $homeSheet.Range('D35').Value2 = '経過措置7%（未検証）'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-028*' -or
        [string]$homeSheet.Range('B38').Value2 -ne '') {
        throw 'Pasted unsupported 2022 mortgage eligibility escaped HOLD'
    }
    $homeSheet.Range('D35').Value2 = '通常5%確認'
    $extraSheet.Range('B8').Value2 = 4500000.0
    $homeSheet.Range('B33').Value2 = 1000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B38').Value2 0 'No residual possible credit after full income-tax use'
    QA-Stage 'mortgage-2022-cap-rounding-boundaries-pass'
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B33').Value2 = 0.0
    $homeSheet.Range('B34').Value2 = 150000.0
    $extraSheet.Range('B8').Value2 = 500000.0
    $homeSheet.Range('D35').Value2 = '未確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-028*' -or
        [string]$homeSheet.Range('B38').Value2 -ne '') {
        throw '2022 ceiling case failed to restore unverified-result HOLD'
    }
    QA-Stage 'mortgage-2022-cap-ceilings-pass'
    $homeSheet.Range('B35').Value2 = 2024.0
    $homeSheet.Range('D35').Value2 = '経過措置7%確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-029*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw 'Stale 2022-specific mortgage class accepted in another year'
    }
    $homeSheet.Range('D35').Value2 = '未確認'
    $homeSheet.Range('B34').Value2 = -1.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
        throw 'Negative housing possible credit was accepted'
    }
    $homeSheet.Range('D25').ClearContents()
    $extraSheet.Range('B8:B9').ClearContents()
    $homeSheet.Range('B33:B36').ClearContents()
    $homeSheet.Range('D35').Value2 = '未確認'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Housing statutory corrections restored'
    QA-Stage 'mortgage-2025-2026-basic-delta-pass'
    # Independent synthetic cross-check: ordinary salary, spouse, family
    # deductions and housing transfer MUST match the separate Python oracle.
    # These cases never use a personal withholding slip or an actual taxpayer.
    QA-Stage 'family-mortgage-donation-matrix-start'
    foreach ($case in @(
        @{ Year=2025; Spouse=$false; General=0; Special=$false; Under16=0; Deductions=1630000; Levy=374500; Limit=109000; IncomeTax=286500; Housing=13500 },
        @{ Year=2025; Spouse=$true; General=0; Special=$false; Under16=0; Deductions=2010000; Levy=341500; Limit=87000; IncomeTax=221500; Housing=78500 },
        @{ Year=2025; Spouse=$true; General=1; Special=$false; Under16=2; Deductions=2390000; Levy=308500; Limit=79000; IncomeTax=183500; Housing=97500 },
        @{ Year=2025; Spouse=$true; General=0; Special=$true; Under16=0; Deductions=2640000; Levy=296500; Limit=76000; IncomeTax=158500; Housing=97500 },
        @{ Year=2026; Spouse=$false; General=0; Special=$false; Under16=0; Deductions=1670000; Levy=374500; Limit=109000; IncomeTax=278500; Housing=21500 },
        @{ Year=2026; Spouse=$true; General=0; Special=$false; Under16=0; Deductions=2050000; Levy=341500; Limit=87000; IncomeTax=217500; Housing=82500 },
        @{ Year=2026; Spouse=$true; General=1; Special=$false; Under16=2; Deductions=2430000; Levy=308500; Limit=79000; IncomeTax=179500; Housing=97500 },
        @{ Year=2026; Spouse=$true; General=0; Special=$true; Under16=0; Deductions=2680000; Levy=296500; Limit=76000; IncomeTax=154500; Housing=97500 }
    )) {
        $settings.Range('B4').Value2 = [double]$case.Year
        $homeSheet.Range('B4').Value2 = [double]$case.Year
        $homeSheet.Range('B11').Value2 = [double]$case.Year
        $homeSheet.Range('B12').Value2 = 7000000.0
        $homeSheet.Range('B15').Value2 = 0.0
        $homeSheet.Range('B16').Value2 = 1000000.0
        $homeSheet.Range('D11:D23,D25').ClearContents()
        $homeSheet.Range('D22').Value2 = '該当なし'
        $homeSheet.Range('D24').Value2 = 'ワンストップ'
        $homeSheet.Range('B25').Value2 = 'なし'
        $homeSheet.Range('B33').Value2 = [double]$case.IncomeTax
        $homeSheet.Range('B34').Value2 = 300000.0
        $homeSheet.Range('B35').Value2 = 2024.0
        $homeSheet.Range('B36').Value2 = 1.0
        $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
        $relativeSheet.Range('D4:D8').Value2 = '未確認'
        $sourceAudit.Range('B14,B20,B38:B39,B41').ClearContents()
        if ([bool]$case.Spouse) {
            $homeSheet.Range('D17').Value2 = 0.0
        }
        if ([int]$case.General -gt 0) {
            $homeSheet.Range('D11').Value2 = [double]$case.General
        }
        if ([int]$case.Special -eq 1) {
            $homeSheet.Range('D14').Value2 = 0.0
            $relativeSheet.Range('B4').Value2 = 20.0
            $relativeSheet.Range('D4').Value2 = '要件確認済'
            $homeSheet.Range('B25').Value2 = 'あり'
        }
        if ([int]$case.Under16 -gt 0) {
            $homeSheet.Range('D23').Value2 = [double]$case.Under16
            $homeSheet.Range('B25').Value2 = 'あり'
        }
        $excel.Run('TaxLawUpdater.RecalculateCase')
        $key = [string]$case.Year + '-sp' + [string]([int]$case.Spouse) +
               '-gen' + [string]$case.General + '-special' + [string]([int]$case.Special)
        Assert-Value $homeSheet.Range('B13').Value2 5200000 ('Family salary ' + $key)
        Assert-Value $homeSheet.Range('B14').Value2 $case.Deductions ('Family deductions ' + $key)
        Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Family eligibility ' + $key)
        Assert-Value $homeSheet.Range('D8').Value2 $case.Levy ('Resident levy ' + $key)
        Assert-Value $homeSheet.Range('B38').Value2 $case.Housing ('Housing resident transfer ' + $key)
        # The displayed one-stop reference must honor BOTH the nominal
        # pre-housing 20% cap and resident tax remaining after housing credit.
        # These eight documented family cases have enough capacity; a later
        # boundary regression will catch saturation with a smaller balance.
        $availableLevy = [Math]::Max(0.0, [double]$case.Levy - [double]$case.Housing)
        $capacityBound = if ($availableLevy -le 0) { 0.0 } else {
            [Math]::Min([double]$case.Limit,
                [Math]::Floor(($availableLevy + 2000.0) / 1000.0) * 1000.0)
        }
        Assert-Value $homeSheet.Range('B8').Value2 $capacityBound ('One-stop housing capacity ' + $key)
        Assert-Value $homeSheet.Range('B8').Value2 $case.Limit ('Donation estimate ' + $key)
    }
    # Restore the ordinary no-family synthetic workbook state for subsequent
    # safety checks, without persisting any modified values to the ZIP.
    $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
    $relativeSheet.Range('D4:D8').Value2 = '未確認'
    $homeSheet.Range('D11:D23,D25').ClearContents()
    $homeSheet.Range('D22').Value2 = '該当なし'
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $homeSheet.Range('B25').Value2 = 'なし'
    $homeSheet.Range('B33:B36').ClearContents()
    $sourceAudit.Range('B14,B20,B38:B39,B41').ClearContents()
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Family mortgage matrix restore'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Family matrix standard reference restored'
    QA-Stage 'family-mortgage-donation-matrix-pass'
    # Actual Windows Excel proof: filing uses the change in *total tax paid*
    # before/after donation, not the pre-housing 20% statutory reference.
    # All amounts below are synthetic; the workbook and calculations stay
    # isolated from personal documents and any released installation.
    QA-Stage 'mortgage-filing-tax-difference-start'
    $mortgageFiling = $book.Worksheets.Item('住宅確申寄附検算')
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 0.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $homeSheet.Range('D11:D23,D25').ClearContents()
    $homeSheet.Range('D22').Value2 = '該当なし'
    $homeSheet.Range('D24').Value2 = '確定申告'
    $homeSheet.Range('B25').Value2 = 'なし'
    $homeSheet.Range('D35').Value2 = '未確認'
    $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
    $relativeSheet.Range('D4:D8').Value2 = '未確認'
    $sourceAudit.Range('B14,B20,B38:B39,B41').ClearContents()
    $homeSheet.Range('B33').Value2 = 100000.0
    $homeSheet.Range('B34').Value2 = 100000.0
    $homeSheet.Range('B35').Value2 = 2024.0
    $homeSheet.Range('B36').Value2 = 1.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B14').Value2 1670000 'Filing housing national deductions'
    Assert-Value $mortgageFiling.Range('B3').Value2 278500 'Filing housing pre-credit income tax'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Verified filing housing class'
    Assert-Value $homeSheet.Range('D8').Value2 374500 'Filing housing resident levy'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Filing low mortgage donation reference'
    Assert-Value $mortgageFiling.Range('Q50').Value2 2001 'Filing low housing residual 109k donation burden'
    $homeSheet.Range('B33').Value2 = 278500.0
    $homeSheet.Range('B34').Value2 = 300000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Verified fully applied housing'
    Assert-Value $homeSheet.Range('B38').Value2 21500 'Housing resident transfer before donation'
    Assert-Value $homeSheet.Range('B8').Value2 2000 'Filing high mortgage strict 2k reference'
    Assert-Value $mortgageFiling.Range('Q50').Value2 2450 'Filing high housing 109k donation burden'
    $homeSheet.Range('B33').Value2 = 0.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-035*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw 'Unreconciled national housing applied amount exposed donation reference'
    }
    $homeSheet.Range('B33').Value2 = 278500.0
    $homeSheet.Range('B35').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'First-year housing tax-return accepted'
    Assert-Value $homeSheet.Range('B8').Value2 2000 'First-year housing filing conservative reference'
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-033*' -or
        [string]$homeSheet.Range('B8').Value2 -ne '') {
        throw 'First-year housing incorrectly permitted one-stop filing'
    }
    $homeSheet.Range('B33:B36').ClearContents()
    $homeSheet.Range('D35').Value2 = '未確認'
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Mortgage filing synthetic regressions restore'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Mortgage filing regression base reference restore'
    QA-Stage 'mortgage-filing-tax-difference-pass'
    # Independently check the negative-rate-basis 90% statutory boundary
    # in REAL Excel rather than trusting the standalone arithmetic oracle.
    QA-Stage 'negative-rate-excel-oracle-start'
    foreach ($case in @(
        @{ Year=2025; Gross=1650000 },
        @{ Year=2026; Gross=1740000 }
    )) {
        $settings.Range('B4').Value2 = [double]$case.Year
        $homeSheet.Range('B4').Value2 = [double]$case.Year
        $homeSheet.Range('B11').Value2 = [double]$case.Year
        $homeSheet.Range('B12').Value2 = [double]$case.Gross
        $homeSheet.Range('B15').Value2 = 0.0
        $homeSheet.Range('B16').Value2 = 70000.0
        $homeSheet.Range('B25').Value2 = 'なし'
        $homeSheet.Range('D11:D23,D25').ClearContents()
        $homeSheet.Range('D22').Value2 = '該当なし'
        $homeSheet.Range('D24').Value2 = 'ワンストップ'
        $homeSheet.Range('B33:B36').ClearContents()
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B13').Value2 1000000 ('Low salary income ' + $case.Year)
        Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Low salary eligibility ' + $case.Year)
        Assert-Value $homeSheet.Range('D8').Value2 47500 ('Low salary levy ' + $case.Year)
        Assert-Value $residentSheet.Range('B21').Value2 0 ('Negative basis marginal income-tax rate ' + $case.Year)
        Assert-Value $residentSheet.Range('B22').Value2 0.9 ('Negative basis 90pct special ratio ' + $case.Year)
        Assert-Value $homeSheet.Range('B8').Value2 12000 ('Negative basis ceiling ' + $case.Year)
    }
    # Nondependent special relatives and ineligible spouses cannot inflate
    # the resident income-levy exemption threshold.
    QA-Stage 'family-income-levy-exemption-excel-start'
    foreach ($case in @(
        @{ Year=2025; Gross=1650000 },
        @{ Year=2026; Gross=1740000 }
    )) {
        foreach ($kind in @('relative_special', 'spouse_special', 'under16')) {
            $settings.Range('B4').Value2 = [double]$case.Year
            $homeSheet.Range('B4').Value2 = [double]$case.Year
            $homeSheet.Range('B11').Value2 = [double]$case.Year
            $homeSheet.Range('B12').Value2 = [double]$case.Gross
            $homeSheet.Range('B15').Value2 = 0.0
            $homeSheet.Range('B16').Value2 = 70000.0
            $homeSheet.Range('B25').Value2 = 'なし'
            $homeSheet.Range('D11:D23,D25').ClearContents()
            $homeSheet.Range('D22').Value2 = '該当なし'
            $homeSheet.Range('D24').Value2 = 'ワンストップ'
            $homeSheet.Range('B33:B36').ClearContents()
            $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
            $relativeSheet.Range('D4:D8').Value2 = '未確認'
            if ($kind -eq 'relative_special') {
                $homeSheet.Range('D14').Value2 = 900000.0
                $relativeSheet.Range('B4').Value2 = 20.0
                $relativeSheet.Range('D4').Value2 = '要件確認済'
            }
            elseif ($kind -eq 'spouse_special') {
                $homeSheet.Range('D17').Value2 = 900000.0
            }
            else {
                $homeSheet.Range('D23').Value2 = 1.0
                $homeSheet.Range('B25').Value2 = 'あり'
            }
            $excel.Run('TaxLawUpdater.RecalculateCase')
            $context = [string]$case.Year + '-' + $kind
            Assert-Value $homeSheet.Range('B13').Value2 1000000 ('Family income basis ' + $context)
            if ($kind -eq 'relative_special') {
                Assert-Value $relativeSheet.Range('G4').Value2 '特定親族特別控除' ('Special relative category ' + $context)
            }
            if ($kind -eq 'under16') {
                Assert-Value ([string]$homeSheet.Range('B8').Value2) '' ('Under-16 income-levy exemption holds limit ' + $context)
            }
            else {
                Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Nondependent income does not create false exemption ' + $context)
            }
        }
    }
    $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
    $relativeSheet.Range('D4:D8').Value2 = '未確認'
    $homeSheet.Range('D11:D23,D25').ClearContents()
    $homeSheet.Range('B25').Value2 = 'なし'
    QA-Stage 'family-income-levy-exemption-excel-pass'
    # The 2025/2026 spouse income criterion (580,000 / 620,000 yen)
    # determines whether a spouse counts as a same-livelihood spouse
    # for the income-levy exemption. A special-spouse deduction alone
    # does NOT establish such family membership. Check the one-yen edge.
    QA-Stage 'spouse-income-exemption-boundary-start'
    foreach ($case in @(
        @{ Year=2025; Gross=1650000; Threshold=580000 },
        @{ Year=2026; Gross=1740000; Threshold=620000 }
    )) {
        foreach ($amount in @(
            ([int]$case.Threshold - 1),
            ([int]$case.Threshold),
            ([int]$case.Threshold + 1)
        )) {
            $settings.Range('B4').Value2 = [double]$case.Year
            $homeSheet.Range('B4').Value2 = [double]$case.Year
            $homeSheet.Range('B11').Value2 = [double]$case.Year
            $homeSheet.Range('B12').Value2 = [double]$case.Gross
            $homeSheet.Range('B15').Value2 = 0.0
            $homeSheet.Range('B16').Value2 = 70000.0
            $homeSheet.Range('B25').Value2 = 'なし'
            $homeSheet.Range('D11:D23,D25').ClearContents()
            $homeSheet.Range('D22').Value2 = '該当なし'
            $homeSheet.Range('D24').Value2 = 'ワンストップ'
            $homeSheet.Range('B33:B36').ClearContents()
            $homeSheet.Range('D17').Value2 = [double]$amount
            $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
            $relativeSheet.Range('D4:D8').Value2 = '未確認'
            $excel.Run('TaxLawUpdater.RecalculateCase')
            $label = 'Spouse income exemption ' + $case.Year + '/' + $amount
            Assert-Value $homeSheet.Range('B13').Value2 1000000 ($label + ' salary basis')
            if ($amount -le [int]$case.Threshold) {
                # The family-count exemption applies even where the
                # resident taxable-income arithmetic is positive.
                if ([string]$homeSheet.Range('B28').Value2 -eq '正常' -or
                    [string]$homeSheet.Range('B8').Value2 -ne '' -or
                    [string]$homeSheet.Range('D8').Value2 -ne '') {
                    throw ($label + ' wrongly accepted a non-taxable income levy')
                }
            } else {
                Assert-Value $homeSheet.Range('B28').Value2 '正常' ($label + ' eligibility')
                if ([double]$homeSheet.Range('D8').Value2 -le 0 -or
                    [double]$homeSheet.Range('B8').Value2 -le 0) {
                    throw ($label + ' incorrectly counted a special spouse as a dependent')
                }
            }
        }
    }
    $relativeSheet.Range('B4:B8,C7:C8').ClearContents()
    $relativeSheet.Range('D4:D8').Value2 = '未確認'
    $homeSheet.Range('D11:D23,D25').ClearContents()
    QA-Stage 'spouse-income-exemption-boundary-pass'
    # Income-levy exemption uses total income, including ordinary pension,
    # business and miscellaneous amounts. A salary-only check erroneously
    # suppresses genuine taxable cases.
    QA-Stage 'total-income-exemption-real-excel-start'
    $incomeTestExtra = $book.Worksheets.Item('例外・分離課税')
    $incomeTestExtra.Range('B12,B13,B15,B20,B24,B36').ClearContents()
    foreach ($sample in @(
        @{ Year=2025; Gross=1650000.0; WidowGross=1850000.0 },
        @{ Year=2026; Gross=1740000.0; WidowGross=1940000.0 }
    )) {
        $settings.Range('B4').Value2 = [double]$sample.Year
        $homeSheet.Range('B4').Value2 = [double]$sample.Year
        $homeSheet.Range('B11').Value2 = [double]$sample.Year
        $homeSheet.Range('B15').Value2 = 0.0
        $homeSheet.Range('B16').Value2 = 70000.0
        $homeSheet.Range('D11:D23,D25').ClearContents()
        $homeSheet.Range('D22').Value2 = '該当なし'
        $homeSheet.Range('D24').Value2 = 'ワンストップ'
        $homeSheet.Range('B25').Value2 = 'あり'
        $homeSheet.Range('D23').Value2 = 1.0
        $homeSheet.Range('B12').Value2 = [double]$sample.Gross
        $incomeTestExtra.Range('B12').ClearContents()
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B13').Value2 1000000 ('Child salary-only basis '+$sample.Year)
        if ([string]$homeSheet.Range('B28').Value2 -eq '正常' -or
            [string]$homeSheet.Range('B8').Value2 -ne '') {
            throw ('Child salary-only income levy threshold ignored '+$sample.Year)
        }
        # Stale split control B36 is only a source for a genuine B24>0
        # split case. Without split taxable income it cannot re-enable a
        # resident levy that should have been exempt.
        $incomeTestExtra.Range('B36').Value2 = 2000000.0
        $excel.Run('TaxLawUpdater.RecalculateCase')
        if ([string]$homeSheet.Range('B28').Value2 -eq '正常' -or
            [string]$homeSheet.Range('B8').Value2 -ne '') {
            throw ('Stale split amount overrode exemption '+$sample.Year)
        }
        $incomeTestExtra.Range('B36').ClearContents()
        $incomeTestExtra.Range('B12').Value2 = 300000.0
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $incomeTestExtra.Range('B30').Value2 1300000 ('Child total income '+$sample.Year)
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-039*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '' -or
            [string]$homeSheet.Range('D8').Value2 -ne '') {
            throw ('Mixed business and salary estimate escaped HOLD '+$sample.Year)
        }
        if ([double]$book.Worksheets.Item('住民税再計算').Range('B16').Value2 -le 0) {
            throw ('Positive intermediate resident levy suppressed by salary-only exemption '+$sample.Year)
        }
        # Special-status exemption also uses total income, not B13.
        $incomeTestExtra.Range('B12').ClearContents()
        $homeSheet.Range('D23').ClearContents()
        $homeSheet.Range('B25').Value2 = 'なし'
        $homeSheet.Range('D22').Value2 = '寡婦'
        $homeSheet.Range('B12').Value2 = [double]$sample.WidowGross
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B13').Value2 1200000 ('Widow salary basis '+$sample.Year)
        if ([string]$homeSheet.Range('B28').Value2 -eq '正常') {
            throw ('Protected status source-only income was not held '+$sample.Year)
        }
        $incomeTestExtra.Range('B12').Value2 = 300000.0
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $incomeTestExtra.Range('B30').Value2 1500000 ('Widow total income '+$sample.Year)
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-039*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '' -or
            [string]$homeSheet.Range('D8').Value2 -ne '') {
            throw ('Protected-status mixed-income estimate escaped HOLD '+$sample.Year)
        }
    }
    $incomeTestExtra.Range('B12').ClearContents()
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $homeSheet.Range('D11:D23,D25').ClearContents()
    $homeSheet.Range('D22').Value2 = '該当なし'
    $homeSheet.Range('B25').Value2 = 'なし'
    $homeSheet.Range('D24').Value2 = '確定申告'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Total income exemption baseline restored'
    QA-Stage 'total-income-exemption-real-excel-pass'
    $settings.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B4').Value2 = 2026.0
    $homeSheet.Range('B11').Value2 = 2026.0
    $homeSheet.Range('B12').Value2 = 7000000.0
    $homeSheet.Range('B15').Value2 = 285800.0
    $homeSheet.Range('B16').Value2 = 1000000.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Low income test restore'
    QA-Stage 'negative-rate-excel-oracle-pass'
    QA-Stage 'withholding-g43-spouse-review-start'
    $sourceAudit.Range('B40').Value2 = 250000.0
    $homeSheet.Range('D17:D18').ClearContents()
    if ([string]($excel.Run('TaxLawUpdater.SpouseSourceCheckForTest')) -notlike 'ERROR:*') {
        throw 'Missing spouse classification passed G43 review'
    }
    $homeSheet.Range('D17').Value2 = 250001.0
    if ([string]($excel.Run('TaxLawUpdater.SpouseSourceCheckForTest')) -notlike 'ERROR:*') {
        throw 'Wrong spouse income passed G43 review'
    }
    $homeSheet.Range('D17').Value2 = 250000.0
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpouseSourceCheckForTest'))) 'OK' 'Ordinary spouse G43'
    $homeSheet.Range('D18').Value2 = 250000.0
    if ([string]($excel.Run('TaxLawUpdater.SpouseSourceCheckForTest')) -notlike 'ERROR:*') {
        throw 'Two spouse classifications passed G43 review'
    }
    $homeSheet.Range('D17').ClearContents()
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpouseSourceCheckForTest'))) 'OK' 'Elderly spouse G43'
    $sourceAudit.Range('B40').ClearContents()
    $homeSheet.Range('D17:D18').ClearContents()
    Assert-Value ([string]($excel.Run('TaxLawUpdater.SpouseSourceCheckForTest'))) 'OK' 'No G43'
    QA-Stage 'withholding-g43-spouse-review-pass'
    # Unused split-credit inputs must never silently affect an ordinary
    # estimate. All tests use the isolated synthetic Excel workbook.
    QA-Stage 'ordinary-tax-credit-fail-closed-start'
    foreach ($test in @(
        @('D72', 2024.0), @('D73', 30000000.0), @('D74', 140000.0),
        @('D75', 10000.0), @('D76', 5000.0), @('D77', 100000.0))) {
        $address = [string]$test[0]
        $homeSheet.Range($address).Value2 = [double]$test[1]
        $excel.Run('TaxLawUpdater.RecalculateCase')
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-026*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '' -or
            [string]$homeSheet.Range('D8').Value2 -ne '' -or
            [string]$homeSheet.Range('B26').Value2 -ne '追加確認') {
            throw ('Ordinary credit was silently ignored: ' + $address)
        }
        $homeSheet.Range($address).Value2 = 0.0
        $excel.Run('TaxLawUpdater.RecalculateCase')
        Assert-Value $homeSheet.Range('B28').Value2 '正常' ('Credit reset ' + $address)
    }
    foreach ($possible in @($null, 0.0)) {
        $homeSheet.Range('B33').Value2 = 50000.0
        if ($null -eq $possible) { $homeSheet.Range('B34').ClearContents() }
        else { $homeSheet.Range('B34').Value2 = [double]$possible }
        $excel.Run('TaxLawUpdater.RecalculateCase')
        if ([string]$homeSheet.Range('B28').Value2 -notlike 'SAFE-TAX-027*' -or
            [string]$homeSheet.Range('B8').Value2 -ne '') {
            throw 'Mortgage applied credit without possible credit escaped safety gate'
        }
    }
    $homeSheet.Range('B33:B36').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Mortgage missing possible reset'
    QA-Stage 'ordinary-tax-credit-fail-closed-pass'
    # FAIL-14: Excel manual mode with pending formula caches must never leave
    # the old donation amount or a false "計算可能" visible to the operator.
    # Only a freshly owned synthetic workbook and this Excel COM instance
    # are changed; no global Excel options or other processes are touched.
    QA-Stage 'stale-result-manual-calculation-start'
    # Qualify the macro with the isolated test workbook. Application.Run
    # otherwise resolves an unqualified module against the active workbook;
    # the previous PC1 run failed between two adjacent stale-result stages.
    # Never change AutomationSecurity or retry a blocked macro.
    if ([string]$book.FullName -ine $copy) {
        throw 'QA_STALE_MACRO_TARGET_IS_NOT_OWNED_COPY'
    }
    $staleMacroPrefix = "'" + ([string]$book.Name).Replace("'", "''") + "'!TaxLawUpdater."
    $originalCalculation = [int]$excel.Calculation
    $originalMortgage = $homeSheet.Range('B34').Value2
    try {
        $excel.EnableEvents = $true
        $excel.Calculation = -4135 # xlCalculationManual
        $homeSheet.Range('B34').Value2 = 300000.0
        if ([string]$homeSheet.Range('B8').Text -ne '') {
            throw 'Old donation amount remains visibly exposed while calculation is manual'
        }
        if ([string]$homeSheet.Range('B26').Text -eq '計算可能') {
            throw 'Stale "計算可能" status remains visible while calculation is manual'
        }
        if ([string]$homeSheet.Range('A9').Text -notlike '*計算未完了*') {
            throw 'Visible recalculation hold message was not shown'
        }
        $blockedPdf = Join-Path $dir 'must-not-export-stale.pdf'
        if ([bool]$excel.Run(($staleMacroPrefix + 'TryExportDetailsToFileForTest'), $blockedPdf)) {
            throw 'Stale result was allowed to export as PDF'
        }
        if (Test-Path -LiteralPath $blockedPdf) {
            throw 'Stale result created an unsafe PDF file'
        }
    } finally {
        if ($null -eq $originalMortgage -or [string]$originalMortgage -eq '') {
            $homeSheet.Range('B34').ClearContents()
        } else {
            $homeSheet.Range('B34').Value2 = $originalMortgage
        }
        $excel.Calculation = -4105 # xlCalculationAutomatic
        $excel.Run(($staleMacroPrefix + 'RecalculateCase'))
        $excel.EnableEvents = $false
    }
    Assert-Value ([string]$homeSheet.Range('B26').Text) '計算可能' 'Status restored after automatic calculation'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Amount restored after automatic calculation'
    Assert-Value ([string]$homeSheet.Range('B8').Text) '109,000' 'Actual visible amount restored after automatic calculation'
    QA-Stage 'stale-result-manual-calculation-pass'
    # The new thirty-person detail sheet MUST trigger the exact same
    # Workbook_SheetChange stale-result mask as the original home inputs.
    # Changing an age/income on the relative sheet while Excel is in
    # manual calculation mode must never leave a previously approved
    # donation limit or printable PDF visible.
    QA-Stage 'relative-sheet-manual-stale-result-start'
    $activeOwnedCopy = $false
    try {
        $activeOwnedCopy = ([string]$excel.ActiveWorkbook.FullName -ieq $copy)
    } catch {}
    Write-Host ('QA_STALE_MACRO_CONTEXT active_owned_copy=' + $activeOwnedCopy +
        '; target_owned_copy=' + ([string]$book.FullName -ieq $copy))
    if ([string]$book.FullName -ine $copy) {
        throw 'QA_RELATIVE_MACRO_TARGET_IS_NOT_OWNED_COPY'
    }
    $previousRelativeReturnMode = [string]$homeSheet.Range('D24').Value2
    # This fixture tests edit-event masking, not a return-mode deduction
    # requiring independent income-tax relief verification.
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $excel.Run(($staleMacroPrefix + 'RecalculateCase'))
    $previousCalc = [int]$excel.Calculation
    try {
        $excel.EnableEvents = $true
        $excel.Calculation = -4135 # xlCalculationManual
        $relativeSheet.Range('B8').Value2 = 21.0
        if ([string]$homeSheet.Range('B8').Text -ne '') {
            throw 'Editing the relative age left a stale donation limit visible'
        }
        if ([string]$homeSheet.Range('A9').Text -notlike '*計算未完了*') {
            throw 'Relative age edit did not issue a stale-result warning'
        }
        $relativeSheet.Range('C8').Value2 = 900000.0
        $relativeSheet.Range('D8').Value2 = '要件確認済'
        if ([string]$homeSheet.Range('B8').Text -ne '') {
            throw 'Editing fifth-relative income/status exposed an old result'
        }
        if ([string]$homeSheet.Range('B26').Text -eq '計算可能') {
            throw 'Eligibility was shown as valid under manual calculation after editing relatives'
        }
        $blockedRelativePdf = Join-Path $dir 'must-not-export-stale-relative.pdf'
        if ([bool]($excel.Run(($staleMacroPrefix + 'TryExportDetailsToFileForTest'), $blockedRelativePdf))) {
            throw 'Edited relative in manual mode allowed a stale PDF'
        }
        if (Test-Path -LiteralPath $blockedRelativePdf) {
            throw 'Edited relative in manual mode wrote an unsafe PDF file'
        }
    } finally {
        $excel.Calculation = $previousCalc
        $excel.Run(($staleMacroPrefix + 'RecalculateCase'))
        $excel.EnableEvents = $false
    }
    Assert-Value $relativeSheet.Range('E8').Value2 610000 'Fifth-relative tax deduction after auto recalc'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 'Fifth-relative municipal deduction after auto recalc'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Fifth-relative confirmation restores eligibility'
    $relativeSheet.Range('B8,C8').ClearContents()
    $relativeSheet.Range('D8').Value2 = '未確認'
    $homeSheet.Range('D24').Value2 = $previousRelativeReturnMode
    $excel.Run(($staleMacroPrefix + 'RecalculateCase'))
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Normal result restored after clearing test relative'
    QA-Stage 'relative-sheet-manual-stale-result-pass'

    # Exercise the actual GitHub-approved update transaction, not only recalculation.
    # The test runs on an isolated copy; no customer workbook is touched.
    QA-Stage 'approved-update-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.TaxLawUpdateForTest'))) $true 'Online approved-year update'
    QA-Stage 'approved-update-done'
    Assert-Value $settings.Range('B4').Value2 2026 'Approved year persisted in memory'
    Assert-Value $homeSheet.Range('B29').Value2 '2026-11-05-bundled' 'Revision after update'
    if (-not ([string]$homeSheet.Range('B30').Value2).StartsWith('適用済')) {
        throw 'Update status was not recorded'
    }
    $backups = @(Get-ChildItem -LiteralPath (Join-Path $dir 'Furusato_backups') -Filter '*.xlsm' -File)
    if ($backups.Count -ne 1 -or $backups[0].Length -le 20000) {
        throw 'Approved-year update did not produce a usable backup'
    }

    # A non-approved year must be refused *without* modal dialogs or side effects.
    QA-Stage 'approved-update-backup-check-done'
    $oldStatus = [string]$homeSheet.Range('B30').Value2
    $homeSheet.Range('B4').Value2 = 2027.0
    QA-Stage 'unsupported-year-update-start'
    $rejected = -not [bool]($excel.Run('TaxLawUpdater.TaxLawUpdateForTest'))
    QA-Stage 'unsupported-year-update-done'
    if (-not $rejected) { throw 'Unapproved year was accepted' }
    $reason = [string]($excel.Run('TaxLawUpdater.TaxLawUpdateLastFailure'))
    if (-not $reason.Contains('承認対象年')) {
        throw 'Unapproved year returned no expected refusal reason'
    }
    Assert-Value $settings.Range('B4').Value2 2026 'Unapproved update preserved applied year'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldStatus 'Unapproved update preserved status'
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $homeSheet.Range('B8').Value2 '' 'Selected and applied year mismatch'
    $homeSheet.Range('B4').Value2 = 2026.0
    $extraSheet.Range('B21').Value2 = 12000.0
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $homeSheet.Range('B8').Value2 '' 'Unsupported old long-term insurance case'
    Assert-Value $homeSheet.Range('B26').Value2 '追加確認' 'Automatic status on unsupported deduction'
    $extraSheet.Range('B21').ClearContents()
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B26').Value2 '計算可能' 'Automatic status after removing unsupported deduction'
    $homeSheet.Range('D17:D18').Value2 = 0.0
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $homeSheet.Range('B8').Value2 '' 'Duplicate spouse'
    $homeSheet.Range('D17:D18').ClearContents()
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    QA-Stage 'show-details-start'
    $excel.Run('TaxLawUpdater.ShowDetails')
    QA-Stage 'show-details-done'
    Assert-Value $detail.Visible -1 'Details opened by VBA'
    $pdf = Join-Path $dir 'FurusatoQA.pdf'
    QA-Stage 'pdf-export-first-start'
    $pdfDiagnostic = [string]($excel.Run('TaxLawUpdater.ExportDetailsDiagnosticForTest', $pdf))
    if ($pdfDiagnostic -notmatch '^(PASS|HOLD)\|[0-9]+\|-?[0-9]+$') { throw 'PDF_EXPORT_DIAGNOSTIC_INVALID' }
    Write-Host "QA_PDF_EXPORT_DIAGNOSTIC $pdfDiagnostic"
    Assert-Value $pdfDiagnostic 'PASS|100|0' 'VBA PDF export'
    QA-Stage 'pdf-export-first-done'
    if ((Get-Item -LiteralPath $pdf).Length -lt 500) { throw 'Empty or corrupt PDF' }
    $pdfSignature = -join ((Get-Content -LiteralPath $pdf -Encoding Byte -TotalCount 5) | ForEach-Object { [char]$_ })
    Assert-Value $pdfSignature '%PDF-' 'PDF header'
    Assert-Value $detail.Visible -1 'User remains on detail screen after PDF export'
    $originalPdfHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $pdf).Hash
    QA-Stage 'pdf-overwrite-rejection-start'
    $mustRejectPdfOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TryExportDetailsToFileForTest', $pdf)
    )
    QA-Stage 'pdf-overwrite-rejection-done'
    if (-not $mustRejectPdfOverwrite) { throw 'Existing PDF was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $pdf).Hash) $originalPdfHash 'PDF not modified on refusal'
    $excel.Run('TaxLawUpdater.ReturnHome')
    Assert-Value $detail.Visible 2 'Details hidden after return'
    $hiddenPdf = Join-Path $dir 'FurusatoQA_hidden.pdf'
    QA-Stage 'pdf-export-hidden-start'
    $pdfDiagnostic = [string]($excel.Run('TaxLawUpdater.ExportDetailsDiagnosticForTest', $hiddenPdf))
    if ($pdfDiagnostic -notmatch '^(PASS|HOLD)\|[0-9]+\|-?[0-9]+$') { throw 'PDF_EXPORT_DIAGNOSTIC_INVALID' }
    Write-Host "QA_PDF_EXPORT_DIAGNOSTIC $pdfDiagnostic"
    Assert-Value $pdfDiagnostic 'PASS|100|0' 'PDF export from home screen'
    QA-Stage 'pdf-export-hidden-done'
    Assert-Value $detail.Visible 2 'Details returned to hidden after home-screen PDF export'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_pdf_*.pdf' -File).Count -ne 0) {
        throw 'Temporary PDF remained after success or rejected overwrite'
    }

    # Save the case with a real eligible person in the fifth slot.  Check
    # that age, income, eligibility, calculated deductions, and the overall
    # donation result survive SaveCopyAs and reopen. The test is isolated.
    QA-Stage 'relative-fifth-case-persistence-start'
    $previousCaseReturnMode = [string]$homeSheet.Range('D24').Value2
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $relativeSheet.Range('B8').Value2 = 21.0
    $relativeSheet.Range('C8').Value2 = 900000.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('G8').Value2 '特定親族特別控除' 'Fifth saved-relative classification'
    Assert-Value $relativeSheet.Range('E8').Value2 610000 'Fifth saved-relative national deduction'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 'Fifth saved-relative resident deduction'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Case is eligible with fifth relative'
    $expectedSavedDonation = [double]$homeSheet.Range('B8').Value2
    if ($expectedSavedDonation -le 0) { throw 'Five-person case has no valid donation estimate' }
    # Save a separate case file, verify its content, and reject accidental overwrite.
    $casePath = Join-Path $dir 'case_preservation.xlsm'
    QA-Stage 'case-save-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.SaveCaseToFile', $casePath))) $true 'Case save command'
    QA-Stage 'case-save-done'
    if (-not (Test-Path -LiteralPath $casePath)) { throw 'Case save did not create file' }
    if ((Get-Item -LiteralPath $casePath).Length -lt 20000) { throw 'Case save produced a suspiciously small file' }
    $originalCaseHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after successful save'
    }
    QA-Stage 'case-overwrite-rejection-start'
    $mustRejectOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TrySaveCaseToFileForTest', $casePath)
    )
    QA-Stage 'case-overwrite-rejection-done'
    if (-not $mustRejectOverwrite) { throw 'Existing case file was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash) $originalCaseHash 'Case not modified after overwrite refusal'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after failed save'
    }
    $excel.AutomationSecurity = 1
    $excel.EnableEvents = $true
    try {
        QA-Stage 'case-reopen-start'
        $savedCase = $excel.Workbooks.Open($casePath, 0, $true)
        QA-Stage 'case-reopen-done'
    } finally {
        $excel.EnableEvents = $false
        $excel.AutomationSecurity = 3
    }
    try {
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B12').Value2 7000000 'Separate case preserves salary'
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B8').Value2 $expectedSavedDonation 'Saved case preserves fifth-relative donation estimate'
        $savedRelative = $savedCase.Worksheets.Item('特定親族明細')
        Assert-Value $savedRelative.Range('B8').Value2 21 'Saved case keeps fifth-relative age'
        Assert-Value $savedRelative.Range('C8').Value2 900000 'Saved case keeps fifth-relative income'
        Assert-Value $savedRelative.Range('D8').Value2 '要件確認済' 'Saved case keeps fifth-relative eligibility'
        Assert-Value $savedRelative.Range('E8').Value2 610000 'Saved case recalculates fifth-relative national amount'
        Assert-Value $savedRelative.Range('F8').Value2 450000 'Saved case recalculates fifth-relative municipal amount'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('操作画面').Buttons().Item('btnTaxLawUpdate').OnAction) 'case_preservation.xlsm!TaxLawUpdater.TaxLawUpdate' 'Copied case macro ownership'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('計算根拠').Buttons().Item('btnExportDetails').OnAction) 'case_preservation.xlsm!TaxLawUpdater.ExportDetails' 'Copied case PDF macro ownership'
    } finally {
        $savedCase.Close($false)
    }

    # The saved copy retains the confirmed fifth relative, while the
    # isolated main QA copy returns to the original salary-only baseline.
    $relativeSheet.Range('B8,C8').ClearContents()
    $relativeSheet.Range('D8').Value2 = '未確認'
    $homeSheet.Range('D24').Value2 = $previousCaseReturnMode
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Main QA copy restored after relative case-save'
    QA-Stage 'relative-fifth-case-persistence-pass'
    # Reopen the QA copy after a successful case save.
    if ([string]$homeSheet.Range('B26').Formula -notlike '*B28*') {
        throw 'Automatic eligibility formula was lost during save/reopen'
    }
    $homeSheet.Range('B4').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Amount before reopen'


    $book.Save()

    # Inject a failed update *after* the applied year changes (test copy only).
    # This proves that rollback is persisted, not merely restored in memory.
    $originalRegressionFormula = [string]$checks.Range('B49').Formula
    $oldUpdateStatus = [string]$homeSheet.Range('B30').Value2
    QA-Stage 'rollback-injection-start'
    $checks.Range('B49').Formula = '="FAIL"'
    $homeSheet.Range('B4').Value2 = 2025.0
    $failedAfterMutation = -not [bool](
        $excel.Run('TaxLawUpdater.TaxLawUpdateForTest')
    )
    QA-Stage 'rollback-injection-done'
    if (-not $failedAfterMutation) { throw 'Corrupted regression did not abort the transaction' }
    $reason = [string]($excel.Run('TaxLawUpdater.TaxLawUpdateLastFailure'))
    if (-not $reason.Contains('内蔵回帰試験')) {
        throw 'Regression injection returned no expected refusal reason'
    }
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback applied year'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Rollback selected year'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback update status'
    $book.Close($false)
    $book = $null

    # Restore input to approved 2026 and the damaged fixture only AFTER
    # verifying the transaction rollback survived closing without Save.
    $excel.AutomationSecurity = 1
    $book = $excel.Workbooks.Open($copy, 0, $false)
    $excel.AutomationSecurity = 3
    $homeSheet = $book.Worksheets.Item('操作画面')
    $settings = $book.Worksheets.Item('設定・税率')
    $checks = $book.Worksheets.Item('自動回帰テスト')
    $detail = $book.Worksheets.Item('計算根拠')
    QA-Stage 'rollback-reopen-done'
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback persisted across reopen'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Selected year rollback persisted across reopen'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback status persisted across reopen'
    $checks.Range('B49').Formula = $originalRegressionFormula
    $homeSheet.Range('B4').Value2 = 2026.0
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $checks.Range('B49').Value2 'PASS' 'Regression restored after injected fault'
    Assert-Value $homeSheet.Range('B12').Value2 7000000 'Salary retained after reopen'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Estimate retained after reopen'
    Assert-Value $detail.Visible 2 'Calculation details remain hidden after reopen'
    $book.Save()
    $excel.Run('TaxLawUpdater.BindButtons')
    Assert-MacroAction ([string]$homeSheet.Buttons().Item('btnTaxLawUpdate').OnAction) 'FurusatoQA.xlsm!TaxLawUpdater.TaxLawUpdate' 'Reloaded case macro ownership'
    if (-not $detail.PageSetup.PrintArea) { throw 'Calculation details lack print area' }
    # Electronic home print audit on synthetic data; no real user document.
    QA-Stage 'home-overview-pdf-start'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Home print valid status'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Home print donation estimate'
    $homePdf = Join-Path $dir 'home-overview.pdf'
    $homeSheet.ExportAsFixedFormat(0, $homePdf, 0, $true, $false)
    if (-not (Test-Path -LiteralPath $homePdf -PathType Leaf) -or
        (Get-Item -LiteralPath $homePdf).Length -lt 500) {
        throw 'Synthetic home overview PDF missing or empty'
    }
    QA-Stage 'home-overview-pdf-pass'
    QA-Stage 'statutory-split-cases-start'
    . (Join-Path $PSScriptRoot 'test_separate_excel.ps1')
    $splitCases = @(Test-SeparateTaxCases -Excel $excel -Book $book -FixturePath (Join-Path $PSScriptRoot '../taxdata/separate-tax-cases-v1.json') -PdfPath (Join-Path $dir 'split-result.pdf'))
    if ($splitCases.Count -ne 70) { throw 'Split evidence is incomplete' }
    QA-Stage 'statutory-split-70-exact-pass'
    QA-Stage 'statutory-split-pdf-and-safety-recovery-pass'
    # Export only this isolated runner's synthetic PDF output for layout QA.
    if (-not [string]::IsNullOrWhiteSpace($PdfEvidencePath)) {
        if (Test-Path -LiteralPath $PdfEvidencePath) {
            throw 'PDF layout evidence destination already exists'
        }
        [void][IO.Directory]::CreateDirectory($PdfEvidencePath)
        $pdfHashes = [ordered]@{}
        foreach ($name in @('FurusatoQA.pdf', 'FurusatoQA_hidden.pdf', 'split-result.pdf', 'split-result.print-inputs.json', 'home-overview.pdf')) {
            $inputPdf = Join-Path $dir $name
            if (-not (Test-Path -LiteralPath $inputPdf -PathType Leaf)) {
                throw ('Synthetic PDF/layout proof is missing: ' + $name)
            }
            Copy-Item -LiteralPath $inputPdf -Destination (Join-Path $PdfEvidencePath $name) -ErrorAction Stop
            $pdfHashes[$name] = (Get-FileHash -LiteralPath $inputPdf -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($SourceHead) {
            Assert-Value ((Get-FileHash -LiteralPath $Workbook -Algorithm SHA256).Hash) $sourceSha256 'Unchanged workbook during PDF export'
            $printSource = [ordered]@{
                schema = 'furusato-excel-pdf-source/v2'
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                home_print_area = [string]$homeSheet.PageSetup.PrintArea
                detail_print_area = [string]$detail.PageSetup.PrintArea
                files = $pdfHashes
            }
            [IO.File]::WriteAllText((Join-Path $PdfEvidencePath 'pdf_source.json'),
                ($printSource | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
        }
        QA-Stage 'synthetic-pdf-audit-input-export-pass'
    }
    # The importer must not carry one taxpayer's extra income into a
    # different taxpayer case. Same-taxpayer re-import is explicitly allowed
    # to keep these inputs. Exercise the SAME guarded VBA helper used by
    # ImportWithholding, on this disposable FurusatoQA.xlsm only.
    QA-Stage 'import-taxpayer-switch-isolation-start'
    $importExtra = $book.Worksheets.Item('例外・分離課税')
    # Same person, SAME income year may retain independent entries.
    # Same person, DIFFERENT year MUST clear them to avoid mixing 2025
    # business/pension income into a 2026 salary slip.
    $book.Worksheets.Item('操作画面').Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Same person and year preserves independent inputs'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same person but different year forces reset'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $true))) $true 'Different person same year forces reset'
    # A 2025 slip used for tax-year 2026 cannot inherit historical
    # additional income even if the same 2025 slip was previously present.
    $homeSheet.Range('B11').Value2 = 2025.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same prior-year slip with 2026 target must reset additional income'
    $homeSheet.Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Restored current-year reimport may preserve current-year extra income'
    $importExtra.Range('B5').Value2 = 2500000.0
    $importExtra.Range('B6').Value2 = '65歳以上'
    $importExtra.Range('B8').Value2 = 900000.0
    $importExtra.Range('B9').Value2 = 200000.0
    $importExtra.Range('B12').Value2 = 500000.0
    $importExtra.Range('B21').Value2 = 12000.0
    $importExtra.Range('B24').Value2 = 300000.0
    $importExtra.Range('B25').Value2 = '上場株式'
    $importExtra.Range('B26').Value2 = 450000.0
    $importExtra.Range('B33').Value2 = 'あり'
    $importExtra.Range('B36').Value2 = 500000.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $false))) $true 'Same taxpayer import helper completed'
    Assert-Value $importExtra.Range('B5').Value2 2500000 'Same taxpayer preserves pension input'
    Assert-Value $importExtra.Range('B8').Value2 900000 'Same taxpayer preserves miscellaneous income'
    Assert-Value $importExtra.Range('B24').Value2 300000 'Same taxpayer preserves split income'
    Assert-Value $importExtra.Range('B25').Value2 '上場株式' 'Same taxpayer preserves split category'
    Assert-Value $importExtra.Range('B33').Value2 'あり' 'Same taxpayer preserves special cases'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $true))) $true 'New taxpayer import helper completed'
    foreach ($key in @('B5','B6','B8','B9','B12','B21','B24','B26','B36')) {
        Assert-Value ([string]$importExtra.Range($key).Value2) '' ('New taxpayer clears independent input ' + $key)
    }
    Assert-Value $importExtra.Range('B25').Value2 'なし' 'New taxpayer resets split category'
    Assert-Value $importExtra.Range('B33').Value2 'なし' 'New taxpayer resets special cases'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'import-taxpayer-switch-isolation-pass'
    QA-Stage 'all-acceptance-checks-pass'
    $passed = $true
    if ($BatchBridgeOnly) {
        Write-Host 'QA_SOURCE_ONLY_FULL_SYNTHETIC_SUITE_PASS_RELEASE_STILL_HOLD'
    } else {
        Write-Output 'PASS: Windows Excel 52 fixtures; 2025/2026 amounts; approved/rejected updates; persisted fault rollback; backup; VBA PDF/hidden UI/no-overwrite; isolated no-overwrite case-save; save/reopen; button wiring.'
    }
} catch {
    $failureSummary = $_.Exception.Message
    Write-Host ('QA_FAIL_AT_STAGE ' + $script:qaStage + ': ' + $failureSummary)
    throw
} finally {
    # Cleanup is best-effort and must not mask the original test failure.
    # Only the Excel instance created above is quit; other user sessions remain untouched.
    if ($null -ne $savedCase) { try { $savedCase.Close($false) } catch {} }
    if ($null -ne $book) { try { $book.Close($false) } catch {} }
    # Release explicitly retained child handles before quitting our Excel instance.
    foreach ($name in @('splitLink','routeCell','projectionInput','savedRelative',
        'batchSheet','reportSheet','batchEditor','individualExtra','projectionRef',
        'projectionEngine','projectionResident','projectionAdditional','sourceAudit',
        'relativeSheet','familySheet','municipalRoundingSheet','sourceAdjustmentSheet',
        'sourceExtra','extraSheet','whtSheet','engineSheet','residentSheet','allocation',
        'mortgageFiling','incomeTestExtra','importExtra','detail','checks','settings',
        'homeSheet','savedCase','book')) {
        try {
            $obj = Get-Variable -Name $name -ValueOnly -ErrorAction SilentlyContinue
            if ($null -ne $obj -and [Runtime.InteropServices.Marshal]::IsComObject($obj)) {
                [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($obj)
            }
        } catch { Write-Warning 'QA_COM_CHILD_RELEASE_WARNING' }
        Set-Variable -Name $name -Value $null
    }
    $obj = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    if ($null -ne $excel) {
        try { $excel.Quit() } catch { Write-Warning 'QA_EXCEL_QUIT_WARNING' }
        try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel) }
        catch { Write-Warning 'QA_EXCEL_RELEASE_WARNING' }
    }
    $excel = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    # Only sanitized stage identifiers are collected before deleting the
    # disposable QA directory. Credentials and the workbook are never logged.
    $traceFile = Join-Path $dir '_furusato_tax_update_qa.trace'
    if (Test-Path -LiteralPath $traceFile -PathType Leaf) {
        try {
            $traceItems = @(Get-Content -LiteralPath $traceFile -ErrorAction Stop)
            if ($traceItems.Count -gt 0) {
                $lastVbaUpdateStage = [string]$traceItems[-1]
                Write-Host ('QA_TAX_UPDATE_LAST_STAGE ' + $lastVbaUpdateStage)
            }
        } catch { $lastVbaUpdateStage = 'TRACE_READ_FAILED' }
    }
    try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop }
    catch { Write-Warning ('QA temporary folder cleanup failed: ' + $_.Exception.Message) }
    # Source-only evidence never doubles as the release acceptance artifact.
    # It is written even on a partial failure for PC1 root-cause analysis.
    if (-not [string]::IsNullOrWhiteSpace($SourceOnlyEvidencePath)) {
        try {
            $sourceOnlyResult = [ordered]@{
                schema = 'furusato-excel-source-only-acceptance/v1'
                verdict = if ($passed) { 'SOURCE_ONLY_PASS_RELEASE_HOLD' } else { 'SOURCE_ONLY_FAIL_RELEASE_HOLD' }
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                excel_version = $excelVersion
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                last_stage = $script:qaStage
                failed_stage = if ($passed) { '' } else { $script:qaStage }
                tested = @('Excel 52 synthetic regression fixtures',
                           '2025/2026 independent tax calculation',
                           'batch editor -> Python source -> Excel import',
                           'synthetic VBA tax-law update and recovery',
                           'isolated case storage and PDF export')
                bundled_exe_executed = $false
                signed_product_accepted = $false
                release_approved = $false
            }
            $json = $sourceOnlyResult | ConvertTo-Json -Depth 5
            [IO.File]::WriteAllText($SourceOnlyEvidencePath, $json,
                (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            Write-Warning 'Source-only PC1 evidence could not be written'
        }
    }
    # Only synthetic test identifiers are recorded. Do not log machine names,
    # local user names, case contents, registration tokens or environment secrets.
    if (-not [string]::IsNullOrWhiteSpace($EvidencePath)) {
        try {
            $result = if ($passed) { 'PASS' } else { 'FAIL' }
            $report = [ordered]@{
                schema = 'furusato-excel-acceptance/v1'
                status = $result
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                workbook_sha256 = $sourceSha256
                excel_version = $excelVersion
                executed_checks = @(
                    '52 Excel regression fixtures', '2025 and 2026 synthetic salary reference',
                    'approved-year update and backup', 'unapproved 2027 rejection',
                    'persisted failed-update rollback', 'VBA PDF export and no-overwrite',
                    'case save and reopen', 'workbook-specific macro buttons',
                    'A4 one-page print configuration, without actual printer output'
                )
                not_covered = @(
                    'anonymous real withholding or residence tax documents',
                    'physical printing', 'three desktop display conditions',
                    'product signature and production deployment'
                )
                separate_cases = $splitCases
                failure = $failureSummary
                last_stage = $script:qaStage
                last_tax_update_macro_stage = $lastVbaUpdateStage
            }
            $json = $report | ConvertTo-Json -Depth 8
            $encoding = New-Object System.Text.UTF8Encoding($false)
            [IO.File]::WriteAllText($EvidencePath, $json, $encoding)
        } catch {
            Write-Warning ('Could not write isolated Excel acceptance evidence: ' + $_.Exception.Message)
        }
    }
}
) { throw 'PDF_EXPORT_DIAGNOSTIC_INVALID' }
    Write-Host "QA_PDF_EXPORT_DIAGNOSTIC $pdfDiagnostic"
    Assert-Value $pdfDiagnostic 'PASS|100|0' 'VBA PDF export'
    QA-Stage 'pdf-export-first-done'
    if ((Get-Item -LiteralPath $pdf).Length -lt 500) { throw 'Empty or corrupt PDF' }
    $pdfSignature = -join ((Get-Content -LiteralPath $pdf -Encoding Byte -TotalCount 5) | ForEach-Object { [char]$_ })
    Assert-Value $pdfSignature '%PDF-' 'PDF header'
    Assert-Value $detail.Visible -1 'User remains on detail screen after PDF export'
    $originalPdfHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $pdf).Hash
    QA-Stage 'pdf-overwrite-rejection-start'
    $mustRejectPdfOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TryExportDetailsToFileForTest', $pdf)
    )
    QA-Stage 'pdf-overwrite-rejection-done'
    if (-not $mustRejectPdfOverwrite) { throw 'Existing PDF was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $pdf).Hash) $originalPdfHash 'PDF not modified on refusal'
    $excel.Run('TaxLawUpdater.ReturnHome')
    Assert-Value $detail.Visible 2 'Details hidden after return'
    $hiddenPdf = Join-Path $dir 'FurusatoQA_hidden.pdf'
    QA-Stage 'pdf-export-hidden-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ExportDetailsToFile', $hiddenPdf))) $true 'PDF export from home screen'
    QA-Stage 'pdf-export-hidden-done'
    Assert-Value $detail.Visible 2 'Details returned to hidden after home-screen PDF export'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_pdf_*.pdf' -File).Count -ne 0) {
        throw 'Temporary PDF remained after success or rejected overwrite'
    }

    # Save the case with a real eligible person in the fifth slot.  Check
    # that age, income, eligibility, calculated deductions, and the overall
    # donation result survive SaveCopyAs and reopen. The test is isolated.
    QA-Stage 'relative-fifth-case-persistence-start'
    $previousCaseReturnMode = [string]$homeSheet.Range('D24').Value2
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $relativeSheet.Range('B8').Value2 = 21.0
    $relativeSheet.Range('C8').Value2 = 900000.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('G8').Value2 '特定親族特別控除' 'Fifth saved-relative classification'
    Assert-Value $relativeSheet.Range('E8').Value2 610000 'Fifth saved-relative national deduction'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 'Fifth saved-relative resident deduction'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Case is eligible with fifth relative'
    $expectedSavedDonation = [double]$homeSheet.Range('B8').Value2
    if ($expectedSavedDonation -le 0) { throw 'Five-person case has no valid donation estimate' }
    # Save a separate case file, verify its content, and reject accidental overwrite.
    $casePath = Join-Path $dir 'case_preservation.xlsm'
    QA-Stage 'case-save-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.SaveCaseToFile', $casePath))) $true 'Case save command'
    QA-Stage 'case-save-done'
    if (-not (Test-Path -LiteralPath $casePath)) { throw 'Case save did not create file' }
    if ((Get-Item -LiteralPath $casePath).Length -lt 20000) { throw 'Case save produced a suspiciously small file' }
    $originalCaseHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after successful save'
    }
    QA-Stage 'case-overwrite-rejection-start'
    $mustRejectOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TrySaveCaseToFileForTest', $casePath)
    )
    QA-Stage 'case-overwrite-rejection-done'
    if (-not $mustRejectOverwrite) { throw 'Existing case file was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash) $originalCaseHash 'Case not modified after overwrite refusal'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after failed save'
    }
    $excel.AutomationSecurity = 1
    $excel.EnableEvents = $true
    try {
        QA-Stage 'case-reopen-start'
        $savedCase = $excel.Workbooks.Open($casePath, 0, $true)
        QA-Stage 'case-reopen-done'
    } finally {
        $excel.EnableEvents = $false
        $excel.AutomationSecurity = 3
    }
    try {
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B12').Value2 7000000 'Separate case preserves salary'
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B8').Value2 $expectedSavedDonation 'Saved case preserves fifth-relative donation estimate'
        $savedRelative = $savedCase.Worksheets.Item('特定親族明細')
        Assert-Value $savedRelative.Range('B8').Value2 21 'Saved case keeps fifth-relative age'
        Assert-Value $savedRelative.Range('C8').Value2 900000 'Saved case keeps fifth-relative income'
        Assert-Value $savedRelative.Range('D8').Value2 '要件確認済' 'Saved case keeps fifth-relative eligibility'
        Assert-Value $savedRelative.Range('E8').Value2 610000 'Saved case recalculates fifth-relative national amount'
        Assert-Value $savedRelative.Range('F8').Value2 450000 'Saved case recalculates fifth-relative municipal amount'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('操作画面').Buttons().Item('btnTaxLawUpdate').OnAction) 'case_preservation.xlsm!TaxLawUpdater.TaxLawUpdate' 'Copied case macro ownership'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('計算根拠').Buttons().Item('btnExportDetails').OnAction) 'case_preservation.xlsm!TaxLawUpdater.ExportDetails' 'Copied case PDF macro ownership'
    } finally {
        $savedCase.Close($false)
    }

    # The saved copy retains the confirmed fifth relative, while the
    # isolated main QA copy returns to the original salary-only baseline.
    $relativeSheet.Range('B8,C8').ClearContents()
    $relativeSheet.Range('D8').Value2 = '未確認'
    $homeSheet.Range('D24').Value2 = $previousCaseReturnMode
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Main QA copy restored after relative case-save'
    QA-Stage 'relative-fifth-case-persistence-pass'
    # Reopen the QA copy after a successful case save.
    if ([string]$homeSheet.Range('B26').Formula -notlike '*B28*') {
        throw 'Automatic eligibility formula was lost during save/reopen'
    }
    $homeSheet.Range('B4').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Amount before reopen'


    $book.Save()

    # Inject a failed update *after* the applied year changes (test copy only).
    # This proves that rollback is persisted, not merely restored in memory.
    $originalRegressionFormula = [string]$checks.Range('B49').Formula
    $oldUpdateStatus = [string]$homeSheet.Range('B30').Value2
    QA-Stage 'rollback-injection-start'
    $checks.Range('B49').Formula = '="FAIL"'
    $homeSheet.Range('B4').Value2 = 2025.0
    $failedAfterMutation = -not [bool](
        $excel.Run('TaxLawUpdater.TaxLawUpdateForTest')
    )
    QA-Stage 'rollback-injection-done'
    if (-not $failedAfterMutation) { throw 'Corrupted regression did not abort the transaction' }
    $reason = [string]($excel.Run('TaxLawUpdater.TaxLawUpdateLastFailure'))
    if (-not $reason.Contains('内蔵回帰試験')) {
        throw 'Regression injection returned no expected refusal reason'
    }
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback applied year'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Rollback selected year'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback update status'
    $book.Close($false)
    $book = $null

    # Restore input to approved 2026 and the damaged fixture only AFTER
    # verifying the transaction rollback survived closing without Save.
    $excel.AutomationSecurity = 1
    $book = $excel.Workbooks.Open($copy, 0, $false)
    $excel.AutomationSecurity = 3
    $homeSheet = $book.Worksheets.Item('操作画面')
    $settings = $book.Worksheets.Item('設定・税率')
    $checks = $book.Worksheets.Item('自動回帰テスト')
    $detail = $book.Worksheets.Item('計算根拠')
    QA-Stage 'rollback-reopen-done'
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback persisted across reopen'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Selected year rollback persisted across reopen'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback status persisted across reopen'
    $checks.Range('B49').Formula = $originalRegressionFormula
    $homeSheet.Range('B4').Value2 = 2026.0
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $checks.Range('B49').Value2 'PASS' 'Regression restored after injected fault'
    Assert-Value $homeSheet.Range('B12').Value2 7000000 'Salary retained after reopen'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Estimate retained after reopen'
    Assert-Value $detail.Visible 2 'Calculation details remain hidden after reopen'
    $book.Save()
    $excel.Run('TaxLawUpdater.BindButtons')
    Assert-MacroAction ([string]$homeSheet.Buttons().Item('btnTaxLawUpdate').OnAction) 'FurusatoQA.xlsm!TaxLawUpdater.TaxLawUpdate' 'Reloaded case macro ownership'
    if (-not $detail.PageSetup.PrintArea) { throw 'Calculation details lack print area' }
    # Electronic home print audit on synthetic data; no real user document.
    QA-Stage 'home-overview-pdf-start'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Home print valid status'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Home print donation estimate'
    $homePdf = Join-Path $dir 'home-overview.pdf'
    $homeSheet.ExportAsFixedFormat(0, $homePdf, 0, $true, $false)
    if (-not (Test-Path -LiteralPath $homePdf -PathType Leaf) -or
        (Get-Item -LiteralPath $homePdf).Length -lt 500) {
        throw 'Synthetic home overview PDF missing or empty'
    }
    QA-Stage 'home-overview-pdf-pass'
    QA-Stage 'statutory-split-cases-start'
    . (Join-Path $PSScriptRoot 'test_separate_excel.ps1')
    $splitCases = @(Test-SeparateTaxCases -Excel $excel -Book $book -FixturePath (Join-Path $PSScriptRoot '../taxdata/separate-tax-cases-v1.json') -PdfPath (Join-Path $dir 'split-result.pdf'))
    if ($splitCases.Count -ne 70) { throw 'Split evidence is incomplete' }
    QA-Stage 'statutory-split-70-exact-pass'
    QA-Stage 'statutory-split-pdf-and-safety-recovery-pass'
    # Export only this isolated runner's synthetic PDF output for layout QA.
    if (-not [string]::IsNullOrWhiteSpace($PdfEvidencePath)) {
        if (Test-Path -LiteralPath $PdfEvidencePath) {
            throw 'PDF layout evidence destination already exists'
        }
        [void][IO.Directory]::CreateDirectory($PdfEvidencePath)
        $pdfHashes = [ordered]@{}
        foreach ($name in @('FurusatoQA.pdf', 'FurusatoQA_hidden.pdf', 'split-result.pdf', 'split-result.print-inputs.json', 'home-overview.pdf')) {
            $inputPdf = Join-Path $dir $name
            if (-not (Test-Path -LiteralPath $inputPdf -PathType Leaf)) {
                throw ('Synthetic PDF/layout proof is missing: ' + $name)
            }
            Copy-Item -LiteralPath $inputPdf -Destination (Join-Path $PdfEvidencePath $name) -ErrorAction Stop
            $pdfHashes[$name] = (Get-FileHash -LiteralPath $inputPdf -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($SourceHead) {
            Assert-Value ((Get-FileHash -LiteralPath $Workbook -Algorithm SHA256).Hash) $sourceSha256 'Unchanged workbook during PDF export'
            $printSource = [ordered]@{
                schema = 'furusato-excel-pdf-source/v2'
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                home_print_area = [string]$homeSheet.PageSetup.PrintArea
                detail_print_area = [string]$detail.PageSetup.PrintArea
                files = $pdfHashes
            }
            [IO.File]::WriteAllText((Join-Path $PdfEvidencePath 'pdf_source.json'),
                ($printSource | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
        }
        QA-Stage 'synthetic-pdf-audit-input-export-pass'
    }
    # The importer must not carry one taxpayer's extra income into a
    # different taxpayer case. Same-taxpayer re-import is explicitly allowed
    # to keep these inputs. Exercise the SAME guarded VBA helper used by
    # ImportWithholding, on this disposable FurusatoQA.xlsm only.
    QA-Stage 'import-taxpayer-switch-isolation-start'
    $importExtra = $book.Worksheets.Item('例外・分離課税')
    # Same person, SAME income year may retain independent entries.
    # Same person, DIFFERENT year MUST clear them to avoid mixing 2025
    # business/pension income into a 2026 salary slip.
    $book.Worksheets.Item('操作画面').Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Same person and year preserves independent inputs'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same person but different year forces reset'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $true))) $true 'Different person same year forces reset'
    # A 2025 slip used for tax-year 2026 cannot inherit historical
    # additional income even if the same 2025 slip was previously present.
    $homeSheet.Range('B11').Value2 = 2025.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same prior-year slip with 2026 target must reset additional income'
    $homeSheet.Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Restored current-year reimport may preserve current-year extra income'
    $importExtra.Range('B5').Value2 = 2500000.0
    $importExtra.Range('B6').Value2 = '65歳以上'
    $importExtra.Range('B8').Value2 = 900000.0
    $importExtra.Range('B9').Value2 = 200000.0
    $importExtra.Range('B12').Value2 = 500000.0
    $importExtra.Range('B21').Value2 = 12000.0
    $importExtra.Range('B24').Value2 = 300000.0
    $importExtra.Range('B25').Value2 = '上場株式'
    $importExtra.Range('B26').Value2 = 450000.0
    $importExtra.Range('B33').Value2 = 'あり'
    $importExtra.Range('B36').Value2 = 500000.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $false))) $true 'Same taxpayer import helper completed'
    Assert-Value $importExtra.Range('B5').Value2 2500000 'Same taxpayer preserves pension input'
    Assert-Value $importExtra.Range('B8').Value2 900000 'Same taxpayer preserves miscellaneous income'
    Assert-Value $importExtra.Range('B24').Value2 300000 'Same taxpayer preserves split income'
    Assert-Value $importExtra.Range('B25').Value2 '上場株式' 'Same taxpayer preserves split category'
    Assert-Value $importExtra.Range('B33').Value2 'あり' 'Same taxpayer preserves special cases'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $true))) $true 'New taxpayer import helper completed'
    foreach ($key in @('B5','B6','B8','B9','B12','B21','B24','B26','B36')) {
        Assert-Value ([string]$importExtra.Range($key).Value2) '' ('New taxpayer clears independent input ' + $key)
    }
    Assert-Value $importExtra.Range('B25').Value2 'なし' 'New taxpayer resets split category'
    Assert-Value $importExtra.Range('B33').Value2 'なし' 'New taxpayer resets special cases'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'import-taxpayer-switch-isolation-pass'
    QA-Stage 'all-acceptance-checks-pass'
    $passed = $true
    if ($BatchBridgeOnly) {
        Write-Host 'QA_SOURCE_ONLY_FULL_SYNTHETIC_SUITE_PASS_RELEASE_STILL_HOLD'
    } else {
        Write-Output 'PASS: Windows Excel 52 fixtures; 2025/2026 amounts; approved/rejected updates; persisted fault rollback; backup; VBA PDF/hidden UI/no-overwrite; isolated no-overwrite case-save; save/reopen; button wiring.'
    }
} catch {
    $failureSummary = $_.Exception.Message
    Write-Host ('QA_FAIL_AT_STAGE ' + $script:qaStage + ': ' + $failureSummary)
    throw
} finally {
    # Cleanup is best-effort and must not mask the original test failure.
    # Only the Excel instance created above is quit; other user sessions remain untouched.
    if ($null -ne $savedCase) { try { $savedCase.Close($false) } catch {} }
    if ($null -ne $book) { try { $book.Close($false) } catch {} }
    # Release explicitly retained child handles before quitting our Excel instance.
    foreach ($name in @('splitLink','routeCell','projectionInput','savedRelative',
        'batchSheet','reportSheet','batchEditor','individualExtra','projectionRef',
        'projectionEngine','projectionResident','projectionAdditional','sourceAudit',
        'relativeSheet','familySheet','municipalRoundingSheet','sourceAdjustmentSheet',
        'sourceExtra','extraSheet','whtSheet','engineSheet','residentSheet','allocation',
        'mortgageFiling','incomeTestExtra','importExtra','detail','checks','settings',
        'homeSheet','savedCase','book')) {
        try {
            $obj = Get-Variable -Name $name -ValueOnly -ErrorAction SilentlyContinue
            if ($null -ne $obj -and [Runtime.InteropServices.Marshal]::IsComObject($obj)) {
                [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($obj)
            }
        } catch { Write-Warning 'QA_COM_CHILD_RELEASE_WARNING' }
        Set-Variable -Name $name -Value $null
    }
    $obj = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    if ($null -ne $excel) {
        try { $excel.Quit() } catch { Write-Warning 'QA_EXCEL_QUIT_WARNING' }
        try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel) }
        catch { Write-Warning 'QA_EXCEL_RELEASE_WARNING' }
    }
    $excel = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    # Only sanitized stage identifiers are collected before deleting the
    # disposable QA directory. Credentials and the workbook are never logged.
    $traceFile = Join-Path $dir '_furusato_tax_update_qa.trace'
    if (Test-Path -LiteralPath $traceFile -PathType Leaf) {
        try {
            $traceItems = @(Get-Content -LiteralPath $traceFile -ErrorAction Stop)
            if ($traceItems.Count -gt 0) {
                $lastVbaUpdateStage = [string]$traceItems[-1]
                Write-Host ('QA_TAX_UPDATE_LAST_STAGE ' + $lastVbaUpdateStage)
            }
        } catch { $lastVbaUpdateStage = 'TRACE_READ_FAILED' }
    }
    try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop }
    catch { Write-Warning ('QA temporary folder cleanup failed: ' + $_.Exception.Message) }
    # Source-only evidence never doubles as the release acceptance artifact.
    # It is written even on a partial failure for PC1 root-cause analysis.
    if (-not [string]::IsNullOrWhiteSpace($SourceOnlyEvidencePath)) {
        try {
            $sourceOnlyResult = [ordered]@{
                schema = 'furusato-excel-source-only-acceptance/v1'
                verdict = if ($passed) { 'SOURCE_ONLY_PASS_RELEASE_HOLD' } else { 'SOURCE_ONLY_FAIL_RELEASE_HOLD' }
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                excel_version = $excelVersion
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                last_stage = $script:qaStage
                failed_stage = if ($passed) { '' } else { $script:qaStage }
                tested = @('Excel 52 synthetic regression fixtures',
                           '2025/2026 independent tax calculation',
                           'batch editor -> Python source -> Excel import',
                           'synthetic VBA tax-law update and recovery',
                           'isolated case storage and PDF export')
                bundled_exe_executed = $false
                signed_product_accepted = $false
                release_approved = $false
            }
            $json = $sourceOnlyResult | ConvertTo-Json -Depth 5
            [IO.File]::WriteAllText($SourceOnlyEvidencePath, $json,
                (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            Write-Warning 'Source-only PC1 evidence could not be written'
        }
    }
    # Only synthetic test identifiers are recorded. Do not log machine names,
    # local user names, case contents, registration tokens or environment secrets.
    if (-not [string]::IsNullOrWhiteSpace($EvidencePath)) {
        try {
            $result = if ($passed) { 'PASS' } else { 'FAIL' }
            $report = [ordered]@{
                schema = 'furusato-excel-acceptance/v1'
                status = $result
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                workbook_sha256 = $sourceSha256
                excel_version = $excelVersion
                executed_checks = @(
                    '52 Excel regression fixtures', '2025 and 2026 synthetic salary reference',
                    'approved-year update and backup', 'unapproved 2027 rejection',
                    'persisted failed-update rollback', 'VBA PDF export and no-overwrite',
                    'case save and reopen', 'workbook-specific macro buttons',
                    'A4 one-page print configuration, without actual printer output'
                )
                not_covered = @(
                    'anonymous real withholding or residence tax documents',
                    'physical printing', 'three desktop display conditions',
                    'product signature and production deployment'
                )
                separate_cases = $splitCases
                failure = $failureSummary
                last_stage = $script:qaStage
                last_tax_update_macro_stage = $lastVbaUpdateStage
            }
            $json = $report | ConvertTo-Json -Depth 8
            $encoding = New-Object System.Text.UTF8Encoding($false)
            [IO.File]::WriteAllText($EvidencePath, $json, $encoding)
        } catch {
            Write-Warning ('Could not write isolated Excel acceptance evidence: ' + $_.Exception.Message)
        }
    }
}
) { throw 'PDF_EXPORT_DIAGNOSTIC_INVALID' }
    Write-Host "QA_PDF_EXPORT_DIAGNOSTIC $pdfDiagnostic"
    Assert-Value $pdfDiagnostic 'PASS|100|0' 'PDF export from home screen'
    QA-Stage 'pdf-export-hidden-done'
    Assert-Value $detail.Visible 2 'Details returned to hidden after home-screen PDF export'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_pdf_*.pdf' -File).Count -ne 0) {
        throw 'Temporary PDF remained after success or rejected overwrite'
    }

    # Save the case with a real eligible person in the fifth slot.  Check
    # that age, income, eligibility, calculated deductions, and the overall
    # donation result survive SaveCopyAs and reopen. The test is isolated.
    QA-Stage 'relative-fifth-case-persistence-start'
    $previousCaseReturnMode = [string]$homeSheet.Range('D24').Value2
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $relativeSheet.Range('B8').Value2 = 21.0
    $relativeSheet.Range('C8').Value2 = 900000.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('G8').Value2 '特定親族特別控除' 'Fifth saved-relative classification'
    Assert-Value $relativeSheet.Range('E8').Value2 610000 'Fifth saved-relative national deduction'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 'Fifth saved-relative resident deduction'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Case is eligible with fifth relative'
    $expectedSavedDonation = [double]$homeSheet.Range('B8').Value2
    if ($expectedSavedDonation -le 0) { throw 'Five-person case has no valid donation estimate' }
    # Save a separate case file, verify its content, and reject accidental overwrite.
    $casePath = Join-Path $dir 'case_preservation.xlsm'
    QA-Stage 'case-save-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.SaveCaseToFile', $casePath))) $true 'Case save command'
    QA-Stage 'case-save-done'
    if (-not (Test-Path -LiteralPath $casePath)) { throw 'Case save did not create file' }
    if ((Get-Item -LiteralPath $casePath).Length -lt 20000) { throw 'Case save produced a suspiciously small file' }
    $originalCaseHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after successful save'
    }
    QA-Stage 'case-overwrite-rejection-start'
    $mustRejectOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TrySaveCaseToFileForTest', $casePath)
    )
    QA-Stage 'case-overwrite-rejection-done'
    if (-not $mustRejectOverwrite) { throw 'Existing case file was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash) $originalCaseHash 'Case not modified after overwrite refusal'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after failed save'
    }
    $excel.AutomationSecurity = 1
    $excel.EnableEvents = $true
    try {
        QA-Stage 'case-reopen-start'
        $savedCase = $excel.Workbooks.Open($casePath, 0, $true)
        QA-Stage 'case-reopen-done'
    } finally {
        $excel.EnableEvents = $false
        $excel.AutomationSecurity = 3
    }
    try {
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B12').Value2 7000000 'Separate case preserves salary'
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B8').Value2 $expectedSavedDonation 'Saved case preserves fifth-relative donation estimate'
        $savedRelative = $savedCase.Worksheets.Item('特定親族明細')
        Assert-Value $savedRelative.Range('B8').Value2 21 'Saved case keeps fifth-relative age'
        Assert-Value $savedRelative.Range('C8').Value2 900000 'Saved case keeps fifth-relative income'
        Assert-Value $savedRelative.Range('D8').Value2 '要件確認済' 'Saved case keeps fifth-relative eligibility'
        Assert-Value $savedRelative.Range('E8').Value2 610000 'Saved case recalculates fifth-relative national amount'
        Assert-Value $savedRelative.Range('F8').Value2 450000 'Saved case recalculates fifth-relative municipal amount'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('操作画面').Buttons().Item('btnTaxLawUpdate').OnAction) 'case_preservation.xlsm!TaxLawUpdater.TaxLawUpdate' 'Copied case macro ownership'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('計算根拠').Buttons().Item('btnExportDetails').OnAction) 'case_preservation.xlsm!TaxLawUpdater.ExportDetails' 'Copied case PDF macro ownership'
    } finally {
        $savedCase.Close($false)
    }

    # The saved copy retains the confirmed fifth relative, while the
    # isolated main QA copy returns to the original salary-only baseline.
    $relativeSheet.Range('B8,C8').ClearContents()
    $relativeSheet.Range('D8').Value2 = '未確認'
    $homeSheet.Range('D24').Value2 = $previousCaseReturnMode
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Main QA copy restored after relative case-save'
    QA-Stage 'relative-fifth-case-persistence-pass'
    # Reopen the QA copy after a successful case save.
    if ([string]$homeSheet.Range('B26').Formula -notlike '*B28*') {
        throw 'Automatic eligibility formula was lost during save/reopen'
    }
    $homeSheet.Range('B4').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Amount before reopen'


    $book.Save()

    # Inject a failed update *after* the applied year changes (test copy only).
    # This proves that rollback is persisted, not merely restored in memory.
    $originalRegressionFormula = [string]$checks.Range('B49').Formula
    $oldUpdateStatus = [string]$homeSheet.Range('B30').Value2
    QA-Stage 'rollback-injection-start'
    $checks.Range('B49').Formula = '="FAIL"'
    $homeSheet.Range('B4').Value2 = 2025.0
    $failedAfterMutation = -not [bool](
        $excel.Run('TaxLawUpdater.TaxLawUpdateForTest')
    )
    QA-Stage 'rollback-injection-done'
    if (-not $failedAfterMutation) { throw 'Corrupted regression did not abort the transaction' }
    $reason = [string]($excel.Run('TaxLawUpdater.TaxLawUpdateLastFailure'))
    if (-not $reason.Contains('内蔵回帰試験')) {
        throw 'Regression injection returned no expected refusal reason'
    }
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback applied year'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Rollback selected year'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback update status'
    $book.Close($false)
    $book = $null

    # Restore input to approved 2026 and the damaged fixture only AFTER
    # verifying the transaction rollback survived closing without Save.
    $excel.AutomationSecurity = 1
    $book = $excel.Workbooks.Open($copy, 0, $false)
    $excel.AutomationSecurity = 3
    $homeSheet = $book.Worksheets.Item('操作画面')
    $settings = $book.Worksheets.Item('設定・税率')
    $checks = $book.Worksheets.Item('自動回帰テスト')
    $detail = $book.Worksheets.Item('計算根拠')
    QA-Stage 'rollback-reopen-done'
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback persisted across reopen'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Selected year rollback persisted across reopen'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback status persisted across reopen'
    $checks.Range('B49').Formula = $originalRegressionFormula
    $homeSheet.Range('B4').Value2 = 2026.0
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $checks.Range('B49').Value2 'PASS' 'Regression restored after injected fault'
    Assert-Value $homeSheet.Range('B12').Value2 7000000 'Salary retained after reopen'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Estimate retained after reopen'
    Assert-Value $detail.Visible 2 'Calculation details remain hidden after reopen'
    $book.Save()
    $excel.Run('TaxLawUpdater.BindButtons')
    Assert-MacroAction ([string]$homeSheet.Buttons().Item('btnTaxLawUpdate').OnAction) 'FurusatoQA.xlsm!TaxLawUpdater.TaxLawUpdate' 'Reloaded case macro ownership'
    if (-not $detail.PageSetup.PrintArea) { throw 'Calculation details lack print area' }
    # Electronic home print audit on synthetic data; no real user document.
    QA-Stage 'home-overview-pdf-start'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Home print valid status'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Home print donation estimate'
    $homePdf = Join-Path $dir 'home-overview.pdf'
    $homeSheet.ExportAsFixedFormat(0, $homePdf, 0, $true, $false)
    if (-not (Test-Path -LiteralPath $homePdf -PathType Leaf) -or
        (Get-Item -LiteralPath $homePdf).Length -lt 500) {
        throw 'Synthetic home overview PDF missing or empty'
    }
    QA-Stage 'home-overview-pdf-pass'
    QA-Stage 'statutory-split-cases-start'
    . (Join-Path $PSScriptRoot 'test_separate_excel.ps1')
    $splitCases = @(Test-SeparateTaxCases -Excel $excel -Book $book -FixturePath (Join-Path $PSScriptRoot '../taxdata/separate-tax-cases-v1.json') -PdfPath (Join-Path $dir 'split-result.pdf'))
    if ($splitCases.Count -ne 70) { throw 'Split evidence is incomplete' }
    QA-Stage 'statutory-split-70-exact-pass'
    QA-Stage 'statutory-split-pdf-and-safety-recovery-pass'
    # Export only this isolated runner's synthetic PDF output for layout QA.
    if (-not [string]::IsNullOrWhiteSpace($PdfEvidencePath)) {
        if (Test-Path -LiteralPath $PdfEvidencePath) {
            throw 'PDF layout evidence destination already exists'
        }
        [void][IO.Directory]::CreateDirectory($PdfEvidencePath)
        $pdfHashes = [ordered]@{}
        foreach ($name in @('FurusatoQA.pdf', 'FurusatoQA_hidden.pdf', 'split-result.pdf', 'split-result.print-inputs.json', 'home-overview.pdf')) {
            $inputPdf = Join-Path $dir $name
            if (-not (Test-Path -LiteralPath $inputPdf -PathType Leaf)) {
                throw ('Synthetic PDF/layout proof is missing: ' + $name)
            }
            Copy-Item -LiteralPath $inputPdf -Destination (Join-Path $PdfEvidencePath $name) -ErrorAction Stop
            $pdfHashes[$name] = (Get-FileHash -LiteralPath $inputPdf -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($SourceHead) {
            Assert-Value ((Get-FileHash -LiteralPath $Workbook -Algorithm SHA256).Hash) $sourceSha256 'Unchanged workbook during PDF export'
            $printSource = [ordered]@{
                schema = 'furusato-excel-pdf-source/v2'
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                home_print_area = [string]$homeSheet.PageSetup.PrintArea
                detail_print_area = [string]$detail.PageSetup.PrintArea
                files = $pdfHashes
            }
            [IO.File]::WriteAllText((Join-Path $PdfEvidencePath 'pdf_source.json'),
                ($printSource | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
        }
        QA-Stage 'synthetic-pdf-audit-input-export-pass'
    }
    # The importer must not carry one taxpayer's extra income into a
    # different taxpayer case. Same-taxpayer re-import is explicitly allowed
    # to keep these inputs. Exercise the SAME guarded VBA helper used by
    # ImportWithholding, on this disposable FurusatoQA.xlsm only.
    QA-Stage 'import-taxpayer-switch-isolation-start'
    $importExtra = $book.Worksheets.Item('例外・分離課税')
    # Same person, SAME income year may retain independent entries.
    # Same person, DIFFERENT year MUST clear them to avoid mixing 2025
    # business/pension income into a 2026 salary slip.
    $book.Worksheets.Item('操作画面').Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Same person and year preserves independent inputs'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same person but different year forces reset'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $true))) $true 'Different person same year forces reset'
    # A 2025 slip used for tax-year 2026 cannot inherit historical
    # additional income even if the same 2025 slip was previously present.
    $homeSheet.Range('B11').Value2 = 2025.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same prior-year slip with 2026 target must reset additional income'
    $homeSheet.Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Restored current-year reimport may preserve current-year extra income'
    $importExtra.Range('B5').Value2 = 2500000.0
    $importExtra.Range('B6').Value2 = '65歳以上'
    $importExtra.Range('B8').Value2 = 900000.0
    $importExtra.Range('B9').Value2 = 200000.0
    $importExtra.Range('B12').Value2 = 500000.0
    $importExtra.Range('B21').Value2 = 12000.0
    $importExtra.Range('B24').Value2 = 300000.0
    $importExtra.Range('B25').Value2 = '上場株式'
    $importExtra.Range('B26').Value2 = 450000.0
    $importExtra.Range('B33').Value2 = 'あり'
    $importExtra.Range('B36').Value2 = 500000.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $false))) $true 'Same taxpayer import helper completed'
    Assert-Value $importExtra.Range('B5').Value2 2500000 'Same taxpayer preserves pension input'
    Assert-Value $importExtra.Range('B8').Value2 900000 'Same taxpayer preserves miscellaneous income'
    Assert-Value $importExtra.Range('B24').Value2 300000 'Same taxpayer preserves split income'
    Assert-Value $importExtra.Range('B25').Value2 '上場株式' 'Same taxpayer preserves split category'
    Assert-Value $importExtra.Range('B33').Value2 'あり' 'Same taxpayer preserves special cases'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $true))) $true 'New taxpayer import helper completed'
    foreach ($key in @('B5','B6','B8','B9','B12','B21','B24','B26','B36')) {
        Assert-Value ([string]$importExtra.Range($key).Value2) '' ('New taxpayer clears independent input ' + $key)
    }
    Assert-Value $importExtra.Range('B25').Value2 'なし' 'New taxpayer resets split category'
    Assert-Value $importExtra.Range('B33').Value2 'なし' 'New taxpayer resets special cases'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'import-taxpayer-switch-isolation-pass'
    QA-Stage 'all-acceptance-checks-pass'
    $passed = $true
    if ($BatchBridgeOnly) {
        Write-Host 'QA_SOURCE_ONLY_FULL_SYNTHETIC_SUITE_PASS_RELEASE_STILL_HOLD'
    } else {
        Write-Output 'PASS: Windows Excel 52 fixtures; 2025/2026 amounts; approved/rejected updates; persisted fault rollback; backup; VBA PDF/hidden UI/no-overwrite; isolated no-overwrite case-save; save/reopen; button wiring.'
    }
} catch {
    $failureSummary = $_.Exception.Message
    Write-Host ('QA_FAIL_AT_STAGE ' + $script:qaStage + ': ' + $failureSummary)
    throw
} finally {
    # Cleanup is best-effort and must not mask the original test failure.
    # Only the Excel instance created above is quit; other user sessions remain untouched.
    if ($null -ne $savedCase) { try { $savedCase.Close($false) } catch {} }
    if ($null -ne $book) { try { $book.Close($false) } catch {} }
    # Release explicitly retained child handles before quitting our Excel instance.
    foreach ($name in @('splitLink','routeCell','projectionInput','savedRelative',
        'batchSheet','reportSheet','batchEditor','individualExtra','projectionRef',
        'projectionEngine','projectionResident','projectionAdditional','sourceAudit',
        'relativeSheet','familySheet','municipalRoundingSheet','sourceAdjustmentSheet',
        'sourceExtra','extraSheet','whtSheet','engineSheet','residentSheet','allocation',
        'mortgageFiling','incomeTestExtra','importExtra','detail','checks','settings',
        'homeSheet','savedCase','book')) {
        try {
            $obj = Get-Variable -Name $name -ValueOnly -ErrorAction SilentlyContinue
            if ($null -ne $obj -and [Runtime.InteropServices.Marshal]::IsComObject($obj)) {
                [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($obj)
            }
        } catch { Write-Warning 'QA_COM_CHILD_RELEASE_WARNING' }
        Set-Variable -Name $name -Value $null
    }
    $obj = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    if ($null -ne $excel) {
        try { $excel.Quit() } catch { Write-Warning 'QA_EXCEL_QUIT_WARNING' }
        try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel) }
        catch { Write-Warning 'QA_EXCEL_RELEASE_WARNING' }
    }
    $excel = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    # Only sanitized stage identifiers are collected before deleting the
    # disposable QA directory. Credentials and the workbook are never logged.
    $traceFile = Join-Path $dir '_furusato_tax_update_qa.trace'
    if (Test-Path -LiteralPath $traceFile -PathType Leaf) {
        try {
            $traceItems = @(Get-Content -LiteralPath $traceFile -ErrorAction Stop)
            if ($traceItems.Count -gt 0) {
                $lastVbaUpdateStage = [string]$traceItems[-1]
                Write-Host ('QA_TAX_UPDATE_LAST_STAGE ' + $lastVbaUpdateStage)
            }
        } catch { $lastVbaUpdateStage = 'TRACE_READ_FAILED' }
    }
    try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop }
    catch { Write-Warning ('QA temporary folder cleanup failed: ' + $_.Exception.Message) }
    # Source-only evidence never doubles as the release acceptance artifact.
    # It is written even on a partial failure for PC1 root-cause analysis.
    if (-not [string]::IsNullOrWhiteSpace($SourceOnlyEvidencePath)) {
        try {
            $sourceOnlyResult = [ordered]@{
                schema = 'furusato-excel-source-only-acceptance/v1'
                verdict = if ($passed) { 'SOURCE_ONLY_PASS_RELEASE_HOLD' } else { 'SOURCE_ONLY_FAIL_RELEASE_HOLD' }
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                excel_version = $excelVersion
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                last_stage = $script:qaStage
                failed_stage = if ($passed) { '' } else { $script:qaStage }
                tested = @('Excel 52 synthetic regression fixtures',
                           '2025/2026 independent tax calculation',
                           'batch editor -> Python source -> Excel import',
                           'synthetic VBA tax-law update and recovery',
                           'isolated case storage and PDF export')
                bundled_exe_executed = $false
                signed_product_accepted = $false
                release_approved = $false
            }
            $json = $sourceOnlyResult | ConvertTo-Json -Depth 5
            [IO.File]::WriteAllText($SourceOnlyEvidencePath, $json,
                (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            Write-Warning 'Source-only PC1 evidence could not be written'
        }
    }
    # Only synthetic test identifiers are recorded. Do not log machine names,
    # local user names, case contents, registration tokens or environment secrets.
    if (-not [string]::IsNullOrWhiteSpace($EvidencePath)) {
        try {
            $result = if ($passed) { 'PASS' } else { 'FAIL' }
            $report = [ordered]@{
                schema = 'furusato-excel-acceptance/v1'
                status = $result
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                workbook_sha256 = $sourceSha256
                excel_version = $excelVersion
                executed_checks = @(
                    '52 Excel regression fixtures', '2025 and 2026 synthetic salary reference',
                    'approved-year update and backup', 'unapproved 2027 rejection',
                    'persisted failed-update rollback', 'VBA PDF export and no-overwrite',
                    'case save and reopen', 'workbook-specific macro buttons',
                    'A4 one-page print configuration, without actual printer output'
                )
                not_covered = @(
                    'anonymous real withholding or residence tax documents',
                    'physical printing', 'three desktop display conditions',
                    'product signature and production deployment'
                )
                separate_cases = $splitCases
                failure = $failureSummary
                last_stage = $script:qaStage
                last_tax_update_macro_stage = $lastVbaUpdateStage
            }
            $json = $report | ConvertTo-Json -Depth 8
            $encoding = New-Object System.Text.UTF8Encoding($false)
            [IO.File]::WriteAllText($EvidencePath, $json, $encoding)
        } catch {
            Write-Warning ('Could not write isolated Excel acceptance evidence: ' + $_.Exception.Message)
        }
    }
}
) { throw 'PDF_EXPORT_DIAGNOSTIC_INVALID' }
    Write-Host "QA_PDF_EXPORT_DIAGNOSTIC $pdfDiagnostic"
    Assert-Value $pdfDiagnostic 'PASS|100|0' 'VBA PDF export'
    QA-Stage 'pdf-export-first-done'
    if ((Get-Item -LiteralPath $pdf).Length -lt 500) { throw 'Empty or corrupt PDF' }
    $pdfSignature = -join ((Get-Content -LiteralPath $pdf -Encoding Byte -TotalCount 5) | ForEach-Object { [char]$_ })
    Assert-Value $pdfSignature '%PDF-' 'PDF header'
    Assert-Value $detail.Visible -1 'User remains on detail screen after PDF export'
    $originalPdfHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $pdf).Hash
    QA-Stage 'pdf-overwrite-rejection-start'
    $mustRejectPdfOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TryExportDetailsToFileForTest', $pdf)
    )
    QA-Stage 'pdf-overwrite-rejection-done'
    if (-not $mustRejectPdfOverwrite) { throw 'Existing PDF was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $pdf).Hash) $originalPdfHash 'PDF not modified on refusal'
    $excel.Run('TaxLawUpdater.ReturnHome')
    Assert-Value $detail.Visible 2 'Details hidden after return'
    $hiddenPdf = Join-Path $dir 'FurusatoQA_hidden.pdf'
    QA-Stage 'pdf-export-hidden-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ExportDetailsToFile', $hiddenPdf))) $true 'PDF export from home screen'
    QA-Stage 'pdf-export-hidden-done'
    Assert-Value $detail.Visible 2 'Details returned to hidden after home-screen PDF export'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_pdf_*.pdf' -File).Count -ne 0) {
        throw 'Temporary PDF remained after success or rejected overwrite'
    }

    # Save the case with a real eligible person in the fifth slot.  Check
    # that age, income, eligibility, calculated deductions, and the overall
    # donation result survive SaveCopyAs and reopen. The test is isolated.
    QA-Stage 'relative-fifth-case-persistence-start'
    $previousCaseReturnMode = [string]$homeSheet.Range('D24').Value2
    $homeSheet.Range('D24').Value2 = 'ワンストップ'
    $relativeSheet.Range('B8').Value2 = 21.0
    $relativeSheet.Range('C8').Value2 = 900000.0
    $relativeSheet.Range('D8').Value2 = '要件確認済'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $relativeSheet.Range('G8').Value2 '特定親族特別控除' 'Fifth saved-relative classification'
    Assert-Value $relativeSheet.Range('E8').Value2 610000 'Fifth saved-relative national deduction'
    Assert-Value $relativeSheet.Range('F8').Value2 450000 'Fifth saved-relative resident deduction'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Case is eligible with fifth relative'
    $expectedSavedDonation = [double]$homeSheet.Range('B8').Value2
    if ($expectedSavedDonation -le 0) { throw 'Five-person case has no valid donation estimate' }
    # Save a separate case file, verify its content, and reject accidental overwrite.
    $casePath = Join-Path $dir 'case_preservation.xlsm'
    QA-Stage 'case-save-start'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.SaveCaseToFile', $casePath))) $true 'Case save command'
    QA-Stage 'case-save-done'
    if (-not (Test-Path -LiteralPath $casePath)) { throw 'Case save did not create file' }
    if ((Get-Item -LiteralPath $casePath).Length -lt 20000) { throw 'Case save produced a suspiciously small file' }
    $originalCaseHash = (Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after successful save'
    }
    QA-Stage 'case-overwrite-rejection-start'
    $mustRejectOverwrite = -not [bool](
        $excel.Run('TaxLawUpdater.TrySaveCaseToFileForTest', $casePath)
    )
    QA-Stage 'case-overwrite-rejection-done'
    if (-not $mustRejectOverwrite) { throw 'Existing case file was overwritten' }
    Assert-Value ((Get-FileHash -Algorithm SHA256 -LiteralPath $casePath).Hash) $originalCaseHash 'Case not modified after overwrite refusal'
    if (@(Get-ChildItem -LiteralPath $dir -Filter '_furusato_case_*.xlsm' -File).Count -ne 0) {
        throw 'Temporary case file remained after failed save'
    }
    $excel.AutomationSecurity = 1
    $excel.EnableEvents = $true
    try {
        QA-Stage 'case-reopen-start'
        $savedCase = $excel.Workbooks.Open($casePath, 0, $true)
        QA-Stage 'case-reopen-done'
    } finally {
        $excel.EnableEvents = $false
        $excel.AutomationSecurity = 3
    }
    try {
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B12').Value2 7000000 'Separate case preserves salary'
        Assert-Value $savedCase.Worksheets.Item('操作画面').Range('B8').Value2 $expectedSavedDonation 'Saved case preserves fifth-relative donation estimate'
        $savedRelative = $savedCase.Worksheets.Item('特定親族明細')
        Assert-Value $savedRelative.Range('B8').Value2 21 'Saved case keeps fifth-relative age'
        Assert-Value $savedRelative.Range('C8').Value2 900000 'Saved case keeps fifth-relative income'
        Assert-Value $savedRelative.Range('D8').Value2 '要件確認済' 'Saved case keeps fifth-relative eligibility'
        Assert-Value $savedRelative.Range('E8').Value2 610000 'Saved case recalculates fifth-relative national amount'
        Assert-Value $savedRelative.Range('F8').Value2 450000 'Saved case recalculates fifth-relative municipal amount'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('操作画面').Buttons().Item('btnTaxLawUpdate').OnAction) 'case_preservation.xlsm!TaxLawUpdater.TaxLawUpdate' 'Copied case macro ownership'
        Assert-MacroAction ([string]$savedCase.Worksheets.Item('計算根拠').Buttons().Item('btnExportDetails').OnAction) 'case_preservation.xlsm!TaxLawUpdater.ExportDetails' 'Copied case PDF macro ownership'
    } finally {
        $savedCase.Close($false)
    }

    # The saved copy retains the confirmed fifth relative, while the
    # isolated main QA copy returns to the original salary-only baseline.
    $relativeSheet.Range('B8,C8').ClearContents()
    $relativeSheet.Range('D8').Value2 = '未確認'
    $homeSheet.Range('D24').Value2 = $previousCaseReturnMode
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Main QA copy restored after relative case-save'
    QA-Stage 'relative-fifth-case-persistence-pass'
    # Reopen the QA copy after a successful case save.
    if ([string]$homeSheet.Range('B26').Formula -notlike '*B28*') {
        throw 'Automatic eligibility formula was lost during save/reopen'
    }
    $homeSheet.Range('B4').Value2 = 2026.0
    $excel.Run('TaxLawUpdater.RecalculateCase')
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Amount before reopen'


    $book.Save()

    # Inject a failed update *after* the applied year changes (test copy only).
    # This proves that rollback is persisted, not merely restored in memory.
    $originalRegressionFormula = [string]$checks.Range('B49').Formula
    $oldUpdateStatus = [string]$homeSheet.Range('B30').Value2
    QA-Stage 'rollback-injection-start'
    $checks.Range('B49').Formula = '="FAIL"'
    $homeSheet.Range('B4').Value2 = 2025.0
    $failedAfterMutation = -not [bool](
        $excel.Run('TaxLawUpdater.TaxLawUpdateForTest')
    )
    QA-Stage 'rollback-injection-done'
    if (-not $failedAfterMutation) { throw 'Corrupted regression did not abort the transaction' }
    $reason = [string]($excel.Run('TaxLawUpdater.TaxLawUpdateLastFailure'))
    if (-not $reason.Contains('内蔵回帰試験')) {
        throw 'Regression injection returned no expected refusal reason'
    }
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback applied year'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Rollback selected year'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback update status'
    $book.Close($false)
    $book = $null

    # Restore input to approved 2026 and the damaged fixture only AFTER
    # verifying the transaction rollback survived closing without Save.
    $excel.AutomationSecurity = 1
    $book = $excel.Workbooks.Open($copy, 0, $false)
    $excel.AutomationSecurity = 3
    $homeSheet = $book.Worksheets.Item('操作画面')
    $settings = $book.Worksheets.Item('設定・税率')
    $checks = $book.Worksheets.Item('自動回帰テスト')
    $detail = $book.Worksheets.Item('計算根拠')
    QA-Stage 'rollback-reopen-done'
    Assert-Value $settings.Range('B4').Value2 2026 'Rollback persisted across reopen'
    Assert-Value $homeSheet.Range('B4').Value2 2026 'Selected year rollback persisted across reopen'
    Assert-Value ([string]$homeSheet.Range('B30').Value2) $oldUpdateStatus 'Rollback status persisted across reopen'
    $checks.Range('B49').Formula = $originalRegressionFormula
    $homeSheet.Range('B4').Value2 = 2026.0
    QA-Stage ('full-rebuild-start-after-' + $script:qaStage)
    $excel.CalculateFullRebuild()
    QA-Stage 'full-rebuild-done'
    Assert-Value $checks.Range('B49').Value2 'PASS' 'Regression restored after injected fault'
    Assert-Value $homeSheet.Range('B12').Value2 7000000 'Salary retained after reopen'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Estimate retained after reopen'
    Assert-Value $detail.Visible 2 'Calculation details remain hidden after reopen'
    $book.Save()
    $excel.Run('TaxLawUpdater.BindButtons')
    Assert-MacroAction ([string]$homeSheet.Buttons().Item('btnTaxLawUpdate').OnAction) 'FurusatoQA.xlsm!TaxLawUpdater.TaxLawUpdate' 'Reloaded case macro ownership'
    if (-not $detail.PageSetup.PrintArea) { throw 'Calculation details lack print area' }
    # Electronic home print audit on synthetic data; no real user document.
    QA-Stage 'home-overview-pdf-start'
    Assert-Value $homeSheet.Range('B28').Value2 '正常' 'Home print valid status'
    Assert-Value $homeSheet.Range('B8').Value2 109000 'Home print donation estimate'
    $homePdf = Join-Path $dir 'home-overview.pdf'
    $homeSheet.ExportAsFixedFormat(0, $homePdf, 0, $true, $false)
    if (-not (Test-Path -LiteralPath $homePdf -PathType Leaf) -or
        (Get-Item -LiteralPath $homePdf).Length -lt 500) {
        throw 'Synthetic home overview PDF missing or empty'
    }
    QA-Stage 'home-overview-pdf-pass'
    QA-Stage 'statutory-split-cases-start'
    . (Join-Path $PSScriptRoot 'test_separate_excel.ps1')
    $splitCases = @(Test-SeparateTaxCases -Excel $excel -Book $book -FixturePath (Join-Path $PSScriptRoot '../taxdata/separate-tax-cases-v1.json') -PdfPath (Join-Path $dir 'split-result.pdf'))
    if ($splitCases.Count -ne 70) { throw 'Split evidence is incomplete' }
    QA-Stage 'statutory-split-70-exact-pass'
    QA-Stage 'statutory-split-pdf-and-safety-recovery-pass'
    # Export only this isolated runner's synthetic PDF output for layout QA.
    if (-not [string]::IsNullOrWhiteSpace($PdfEvidencePath)) {
        if (Test-Path -LiteralPath $PdfEvidencePath) {
            throw 'PDF layout evidence destination already exists'
        }
        [void][IO.Directory]::CreateDirectory($PdfEvidencePath)
        $pdfHashes = [ordered]@{}
        foreach ($name in @('FurusatoQA.pdf', 'FurusatoQA_hidden.pdf', 'split-result.pdf', 'split-result.print-inputs.json', 'home-overview.pdf')) {
            $inputPdf = Join-Path $dir $name
            if (-not (Test-Path -LiteralPath $inputPdf -PathType Leaf)) {
                throw ('Synthetic PDF/layout proof is missing: ' + $name)
            }
            Copy-Item -LiteralPath $inputPdf -Destination (Join-Path $PdfEvidencePath $name) -ErrorAction Stop
            $pdfHashes[$name] = (Get-FileHash -LiteralPath $inputPdf -Algorithm SHA256).Hash.ToLowerInvariant()
        }
        if ($SourceHead) {
            Assert-Value ((Get-FileHash -LiteralPath $Workbook -Algorithm SHA256).Hash) $sourceSha256 'Unchanged workbook during PDF export'
            $printSource = [ordered]@{
                schema = 'furusato-excel-pdf-source/v2'
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                home_print_area = [string]$homeSheet.PageSetup.PrintArea
                detail_print_area = [string]$detail.PageSetup.PrintArea
                files = $pdfHashes
            }
            [IO.File]::WriteAllText((Join-Path $PdfEvidencePath 'pdf_source.json'),
                ($printSource | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
        }
        QA-Stage 'synthetic-pdf-audit-input-export-pass'
    }
    # The importer must not carry one taxpayer's extra income into a
    # different taxpayer case. Same-taxpayer re-import is explicitly allowed
    # to keep these inputs. Exercise the SAME guarded VBA helper used by
    # ImportWithholding, on this disposable FurusatoQA.xlsm only.
    QA-Stage 'import-taxpayer-switch-isolation-start'
    $importExtra = $book.Worksheets.Item('例外・分離課税')
    # Same person, SAME income year may retain independent entries.
    # Same person, DIFFERENT year MUST clear them to avoid mixing 2025
    # business/pension income into a 2026 salary slip.
    $book.Worksheets.Item('操作画面').Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Same person and year preserves independent inputs'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same person but different year forces reset'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $true))) $true 'Different person same year forces reset'
    # A 2025 slip used for tax-year 2026 cannot inherit historical
    # additional income even if the same 2025 slip was previously present.
    $homeSheet.Range('B11').Value2 = 2025.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2025, $false))) $true 'Same prior-year slip with 2026 target must reset additional income'
    $homeSheet.Range('B11').Value2 = 2026.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.ImportResetDecisionForTest', 2026, $false))) $false 'Restored current-year reimport may preserve current-year extra income'
    $importExtra.Range('B5').Value2 = 2500000.0
    $importExtra.Range('B6').Value2 = '65歳以上'
    $importExtra.Range('B8').Value2 = 900000.0
    $importExtra.Range('B9').Value2 = 200000.0
    $importExtra.Range('B12').Value2 = 500000.0
    $importExtra.Range('B21').Value2 = 12000.0
    $importExtra.Range('B24').Value2 = 300000.0
    $importExtra.Range('B25').Value2 = '上場株式'
    $importExtra.Range('B26').Value2 = 450000.0
    $importExtra.Range('B33').Value2 = 'あり'
    $importExtra.Range('B36').Value2 = 500000.0
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $false))) $true 'Same taxpayer import helper completed'
    Assert-Value $importExtra.Range('B5').Value2 2500000 'Same taxpayer preserves pension input'
    Assert-Value $importExtra.Range('B8').Value2 900000 'Same taxpayer preserves miscellaneous income'
    Assert-Value $importExtra.Range('B24').Value2 300000 'Same taxpayer preserves split income'
    Assert-Value $importExtra.Range('B25').Value2 '上場株式' 'Same taxpayer preserves split category'
    Assert-Value $importExtra.Range('B33').Value2 'あり' 'Same taxpayer preserves special cases'
    Assert-Value ([bool]($excel.Run('TaxLawUpdater.PrepareAdditionalIncomeForImportForTest', $true))) $true 'New taxpayer import helper completed'
    foreach ($key in @('B5','B6','B8','B9','B12','B21','B24','B26','B36')) {
        Assert-Value ([string]$importExtra.Range($key).Value2) '' ('New taxpayer clears independent input ' + $key)
    }
    Assert-Value $importExtra.Range('B25').Value2 'なし' 'New taxpayer resets split category'
    Assert-Value $importExtra.Range('B33').Value2 'なし' 'New taxpayer resets special cases'
    $excel.Run('TaxLawUpdater.RecalculateCase')
    QA-Stage 'import-taxpayer-switch-isolation-pass'
    QA-Stage 'all-acceptance-checks-pass'
    $passed = $true
    if ($BatchBridgeOnly) {
        Write-Host 'QA_SOURCE_ONLY_FULL_SYNTHETIC_SUITE_PASS_RELEASE_STILL_HOLD'
    } else {
        Write-Output 'PASS: Windows Excel 52 fixtures; 2025/2026 amounts; approved/rejected updates; persisted fault rollback; backup; VBA PDF/hidden UI/no-overwrite; isolated no-overwrite case-save; save/reopen; button wiring.'
    }
} catch {
    $failureSummary = $_.Exception.Message
    Write-Host ('QA_FAIL_AT_STAGE ' + $script:qaStage + ': ' + $failureSummary)
    throw
} finally {
    # Cleanup is best-effort and must not mask the original test failure.
    # Only the Excel instance created above is quit; other user sessions remain untouched.
    if ($null -ne $savedCase) { try { $savedCase.Close($false) } catch {} }
    if ($null -ne $book) { try { $book.Close($false) } catch {} }
    # Release explicitly retained child handles before quitting our Excel instance.
    foreach ($name in @('splitLink','routeCell','projectionInput','savedRelative',
        'batchSheet','reportSheet','batchEditor','individualExtra','projectionRef',
        'projectionEngine','projectionResident','projectionAdditional','sourceAudit',
        'relativeSheet','familySheet','municipalRoundingSheet','sourceAdjustmentSheet',
        'sourceExtra','extraSheet','whtSheet','engineSheet','residentSheet','allocation',
        'mortgageFiling','incomeTestExtra','importExtra','detail','checks','settings',
        'homeSheet','savedCase','book')) {
        try {
            $obj = Get-Variable -Name $name -ValueOnly -ErrorAction SilentlyContinue
            if ($null -ne $obj -and [Runtime.InteropServices.Marshal]::IsComObject($obj)) {
                [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($obj)
            }
        } catch { Write-Warning 'QA_COM_CHILD_RELEASE_WARNING' }
        Set-Variable -Name $name -Value $null
    }
    $obj = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    if ($null -ne $excel) {
        try { $excel.Quit() } catch { Write-Warning 'QA_EXCEL_QUIT_WARNING' }
        try { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel) }
        catch { Write-Warning 'QA_EXCEL_RELEASE_WARNING' }
    }
    $excel = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    # Only sanitized stage identifiers are collected before deleting the
    # disposable QA directory. Credentials and the workbook are never logged.
    $traceFile = Join-Path $dir '_furusato_tax_update_qa.trace'
    if (Test-Path -LiteralPath $traceFile -PathType Leaf) {
        try {
            $traceItems = @(Get-Content -LiteralPath $traceFile -ErrorAction Stop)
            if ($traceItems.Count -gt 0) {
                $lastVbaUpdateStage = [string]$traceItems[-1]
                Write-Host ('QA_TAX_UPDATE_LAST_STAGE ' + $lastVbaUpdateStage)
            }
        } catch { $lastVbaUpdateStage = 'TRACE_READ_FAILED' }
    }
    try { Remove-Item -LiteralPath $dir -Recurse -Force -ErrorAction Stop }
    catch { Write-Warning ('QA temporary folder cleanup failed: ' + $_.Exception.Message) }
    # Source-only evidence never doubles as the release acceptance artifact.
    # It is written even on a partial failure for PC1 root-cause analysis.
    if (-not [string]::IsNullOrWhiteSpace($SourceOnlyEvidencePath)) {
        try {
            $sourceOnlyResult = [ordered]@{
                schema = 'furusato-excel-source-only-acceptance/v1'
                verdict = if ($passed) { 'SOURCE_ONLY_PASS_RELEASE_HOLD' } else { 'SOURCE_ONLY_FAIL_RELEASE_HOLD' }
                source_head = $SourceHead
                workbook_sha256 = $sourceSha256.ToLowerInvariant()
                excel_version = $excelVersion
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                last_stage = $script:qaStage
                failed_stage = if ($passed) { '' } else { $script:qaStage }
                tested = @('Excel 52 synthetic regression fixtures',
                           '2025/2026 independent tax calculation',
                           'batch editor -> Python source -> Excel import',
                           'synthetic VBA tax-law update and recovery',
                           'isolated case storage and PDF export')
                bundled_exe_executed = $false
                signed_product_accepted = $false
                release_approved = $false
            }
            $json = $sourceOnlyResult | ConvertTo-Json -Depth 5
            [IO.File]::WriteAllText($SourceOnlyEvidencePath, $json,
                (New-Object System.Text.UTF8Encoding($false)))
        } catch {
            Write-Warning 'Source-only PC1 evidence could not be written'
        }
    }
    # Only synthetic test identifiers are recorded. Do not log machine names,
    # local user names, case contents, registration tokens or environment secrets.
    if (-not [string]::IsNullOrWhiteSpace($EvidencePath)) {
        try {
            $result = if ($passed) { 'PASS' } else { 'FAIL' }
            $report = [ordered]@{
                schema = 'furusato-excel-acceptance/v1'
                status = $result
                started_utc = $startedUtc
                finished_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
                workbook_sha256 = $sourceSha256
                excel_version = $excelVersion
                executed_checks = @(
                    '52 Excel regression fixtures', '2025 and 2026 synthetic salary reference',
                    'approved-year update and backup', 'unapproved 2027 rejection',
                    'persisted failed-update rollback', 'VBA PDF export and no-overwrite',
                    'case save and reopen', 'workbook-specific macro buttons',
                    'A4 one-page print configuration, without actual printer output'
                )
                not_covered = @(
                    'anonymous real withholding or residence tax documents',
                    'physical printing', 'three desktop display conditions',
                    'product signature and production deployment'
                )
                separate_cases = $splitCases
                failure = $failureSummary
                last_stage = $script:qaStage
                last_tax_update_macro_stage = $lastVbaUpdateStage
            }
            $json = $report | ConvertTo-Json -Depth 8
            $encoding = New-Object System.Text.UTF8Encoding($false)
            [IO.File]::WriteAllText($EvidencePath, $json, $encoding)
        } catch {
            Write-Warning ('Could not write isolated Excel acceptance evidence: ' + $_.Exception.Message)
        }
    }
}
