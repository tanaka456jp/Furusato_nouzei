param([Parameter(Mandatory=$true)][string]$FixtureDirectory)
$ErrorActionPreference = 'Stop'
if ($env:RUNNER_NAME -cne 'PC1-Furusato-Excel') { throw 'WRONG_RESEARCH_RUNNER' }
$path = Join-Path $FixtureDirectory 'research.xlsx'
$proof = Get-Content -LiteralPath (Join-Path $FixtureDirectory 'expected.json') -Raw -Encoding UTF8 | ConvertFrom-Json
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
    if ($book.Worksheets.Count -ne 1 -or $book.HasVBProject -or -not $book.ReadOnly) { throw 'RESEARCH_BOOK_SCOPE' }
    $screen=$book.Worksheets.Item(1)
    if ($screen.Name -cne '課税所得入力・研究') { throw 'RESEARCH_SHEET_MISMATCH' }
    $excel.Calculation=-4105
    $count=0; $crossCount=0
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
        if ($case.expected.B49 -gt 0) {
            $crossCount++
            [void]$screen.Range('B19').ClearContents()
            $excel.CalculateFull()
            if ([string]$screen.Range('B28').Value2 -ceq '研究試算可能') { throw 'MISSING_REMAINDER_NOT_BLOCKED' }
            foreach ($addr in @('B29','B30','B31','B48','B49')) {
                if ([string]$screen.Range($addr).Value2 -ne '') { throw 'STALE_RESEARCH_RESULT' }
            }
        }
        $count++
    }
    if ($count -ne 30 -or $crossCount -lt 1) { throw 'RESEARCH_COVERAGE' }
    Write-Output ("DIRECT_TAXABLE_PC1_REAL_EXCEL_TRIAL_PARITY_PASS cases=" + $count + " cross=" + $crossCount + " synthetic only; release HOLD")
} finally {
    if ($screen) { [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($screen) }
    if ($book) { $book.Close($false); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($book) }
    if ($excel) { $excel.Quit(); [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel) }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
