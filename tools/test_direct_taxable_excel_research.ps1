param([Parameter(Mandatory=$true)][string]$FixtureDirectory, [string]$IntegratedWorkbook = '')
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_NAME -cne 'PC1-Furusato-Excel') { throw 'WRONG_RESEARCH_RUNNER' }
$path = Join-Path $FixtureDirectory 'research.xlsx'
$manifestName = 'expected.json'
if ($IntegratedWorkbook) {
    $path = (Resolve-Path -LiteralPath $IntegratedWorkbook).Path
    $manifestName = 'integrated-expected.json'
}
$proof = Get-Content -LiteralPath (Join-Path $FixtureDirectory $manifestName) -Raw -Encoding UTF8 | ConvertFrom-Json
if ($IntegratedWorkbook -and ($env:GITHUB_RUN_ATTEMPT -cnotmatch '^[1-9][0-9]*$' -or $proof.runAttempt -isnot [string] -or $proof.runAttempt -cne $env:GITHUB_RUN_ATTEMPT)) { throw 'INTEGRATED_RESEARCH_ATTEMPT_HOLD' }
if ($IntegratedWorkbook -and ($proof.integratedReview -ne $true -or [IO.Path]::GetFileName($path) -cne 'Furusato_nouzei.xlsm')) { throw 'INTEGRATED_RESEARCH_MANIFEST_HOLD' }
if ($proof.schema -cne 'direct-taxable-excel-research/v1' -or $proof.sourceSha -cne $env:GITHUB_SHA -or $proof.runId -cne $env:GITHUB_RUN_ID -or $proof.syntheticOnly -ne $true -or $proof.release -cne 'HOLD' -or $proof.cases.Count -ne 30) { throw 'RESEARCH_MANIFEST_MISMATCH' }
if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $proof.bookSha256) { throw 'RESEARCH_WORKBOOK_HASH_MISMATCH' }
# Never touch a user workbook or an existing Excel instance.
if (Get-Process -Name EXCEL -ErrorAction SilentlyContinue) { throw 'EXCEL_ALREADY_RUNNING_RESEARCH_HOLD' }
$excel=$null; $book=$null; $screen=$null
try {
    $excel=New-Object -ComObject Excel.Application
    $excel.Visible=$false
    $excel.DisplayAlerts=$false
    $excel.EnableEvents=$false
    $excel.AutomationSecurity=3
    $book=$excel.Workbooks.Open($path,0,$true)
    if (-not $book.ReadOnly) { throw 'RESEARCH_BOOK_NOT_READONLY' }
    if ($IntegratedWorkbook) {
        if (-not $book.HasVBProject -or [string]$book.Worksheets.Item('操作画面').Range('A1').Value2 -notlike '*統合検証専用・正式配布HOLD*') { throw 'INTEGRATED_REVIEW_SCOPE' }
    } elseif ($book.Worksheets.Count -ne 2 -or $book.HasVBProject) { throw 'RESEARCH_BOOK_SCOPE' }
    $grid=$book.Worksheets.Item('研究探索明細')
    if ($grid.Name -cne '研究探索明細' -or $grid.Visible -ne 0 -or -not $grid.ProtectContents) { throw 'RESEARCH_GRID_SHEET_SCOPE' }
    [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($grid)
    $screen=$book.Worksheets.Item('課税所得入力・研究')
    Write-Output 'DIRECT_TAXABLE_RESEARCH_BOOK_OPEN_PASS'
    if ($screen.Name -cne '課税所得入力・研究') { throw 'RESEARCH_SHEET_MISMATCH' }
    $excel.Calculation=-4135
    $count=0; $crossCount=0; $gridCount=0; $fallbackCount=0
    function Assert-ResearchGrid($sheet,$expected,$caseIndex) {
        foreach ($addr in @('B52','B53','B54','B55','B57')) {
            $actual=$sheet.Range($addr).Value2
            $wanted=$expected.PSObject.Properties[$addr].Value
            if ($null -eq $wanted) {
                if ([string]$actual -ne '') { throw ('GRID_RESULT_NOT_SUPPRESSED case=' + $caseIndex + ' field=' + $addr) }
            } elseif ($wanted -is [string]) {
                if ([string]$actual -cne $wanted) { throw ('GRID_SCOPE_MISMATCH case=' + $caseIndex + ' field=' + $addr) }
            } elseif ($null -eq $actual -or $actual -is [string] -or [double]$actual -ne [double]$wanted) {
                throw ('GRID_NUMERIC_MISMATCH case=' + $caseIndex + ' field=' + $addr)
            }
        }
    }
    $inputs=@('B4','B5','B9','B10','C9','C10','B14','B15','B16','B17','B19','B26','B27')
    foreach ($case in $proof.cases) {
        foreach ($addr in $inputs) {
            $value=$case.cells.PSObject.Properties[$addr].Value
            $cell=$screen.Range([string]$addr)
            if ($null -eq $value) { [void]$cell.ClearContents() }
            elseif ($value -is [string]) { $cell.Value2=[string]$value }
            else { $cell.Value2=[double]$value }
        }
        $excel.CalculateFull()
        if ($excel.CalculationState -ne 0 -or [string]$screen.Range('B28').Value2 -cne '研究試算可能') { throw ('RESEARCH_CALC_HOLD case=' + $count) }
        foreach ($addr in @('B29','B30','B31','B48','B49')) {
            $value=$screen.Range($addr).Value2
            $expected=$case.expected.PSObject.Properties[$addr].Value
            if ($null -eq $value -or $value -is [string] -or [double]$value -ne [double]$expected) { throw ('RESEARCH_NUMERIC_MISMATCH case=' + $count + ' field=' + $addr) }
        }
        if ([string]$screen.Range('B23').Value2 -cne '未提供（研究専用）') { throw 'CERTIFIED_LIMIT_LEAK' }
        Assert-ResearchGrid $screen $case.grid $count
        $gridCount++
        if ($case.expected.B49 -gt 0) {
            $crossCount++
            [void]$screen.Range('B19').ClearContents()
            $excel.CalculateFull()
            if ([string]$screen.Range('B28').Value2 -ceq '研究試算可能') { throw 'MISSING_REMAINDER_NOT_BLOCKED' }
            Assert-ResearchGrid $screen $case.ordinaryGrid $count
            $fallbackCount++
            foreach ($addr in @('B29','B30','B31','B48','B49')) {
                if ([string]$screen.Range($addr).Value2 -ne '') { throw 'STALE_RESEARCH_RESULT' }
            }
        }
        $count++
    }
    if ($count -ne 30 -or $crossCount -lt 1 -or $gridCount -ne 30 -or $fallbackCount -ne $crossCount) { throw 'RESEARCH_COVERAGE' }
    [void]$screen.Range('B14').ClearContents()
    $excel.CalculateFull()
    foreach ($addr in @('B53','B54','B55','B57')) {
        if ([string]$screen.Range($addr).Value2 -ne '') { throw 'STALE_GRID_OUTPUT' }
    }
    $excel.Calculation=-4105
    if ($IntegratedWorkbook) {
        $operationSheet=$book.Worksheets.Item('操作画面')
        if ([string]$operationSheet.Range('B8').Value2 -ne '' -or [string]$operationSheet.Range('B12').Value2 -ne '') { throw 'DIRECT_RESEARCH_LEAKED_INTO_STANDARD_INPUT_OR_LIMIT' }
        [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($operationSheet)
        Write-Output 'INTEGRATED_DIRECT_REVIEW_XLSM_STANDARD_INPUT_UNCHANGED'
    }
    Write-Output ("DIRECT_TAXABLE_PC1_REAL_EXCEL_GRID_PARITY_PASS cases=" + $gridCount + " fallback=" + $fallbackCount + " synthetic only; release HOLD")
    Write-Output ("DIRECT_TAXABLE_PC1_REAL_EXCEL_TRIAL_PARITY_PASS cases=" + $count + " cross=" + $crossCount + " synthetic only; release HOLD")
} finally {
    if ($screen) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($screen) }
    if ($book) { $book.Close($false); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($book) }
    if ($excel) { $excel.Quit(); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
