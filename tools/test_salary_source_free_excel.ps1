param([Parameter(Mandatory=$true)][string]$FixtureDirectory, [string]$IntegratedWorkbook = '')
$ErrorActionPreference='Stop'
if ($env:RUNNER_NAME -cne 'PC1-Furusato-Excel') { throw 'WRONG_RESEARCH_RUNNER' }
$path=Join-Path $FixtureDirectory 'salary.xlsx'
$manifestName='salary-expected.json'
if ($IntegratedWorkbook) {
 $path=(Resolve-Path -LiteralPath $IntegratedWorkbook).Path
 $manifestName='integrated-salary-expected.json'
}
$p=Get-Content -LiteralPath (Join-Path $FixtureDirectory $manifestName) -Raw -Encoding UTF8 | ConvertFrom-Json
if ($IntegratedWorkbook -and ($env:GITHUB_RUN_ATTEMPT -cnotmatch '^[1-9][0-9]*$' -or $p.runAttempt -isnot [string] -or $p.runAttempt -cne $env:GITHUB_RUN_ATTEMPT)) { throw 'INTEGRATED_SALARY_ATTEMPT_HOLD' }
if ($IntegratedWorkbook -and ($p.integratedReview -ne $true -or [IO.Path]::GetFileName($path) -cne 'Furusato_nouzei.xlsm')) {throw 'INTEGRATED_SALARY_MANIFEST_HOLD'}
if ($p.schema -cne 'source-free-salary-research/v1' -or $p.sourceSha -cne $env:GITHUB_SHA -or $p.runId -cne $env:GITHUB_RUN_ID -or $p.syntheticOnly -ne $true -or $p.release -cne 'HOLD' -or $p.cases.Count -ne 52) {throw 'SALARY_MANIFEST_HOLD'}
if ((Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant() -cne $p.bookSha256) {throw 'SALARY_HASH_HOLD'}
$existingExcel=@(Get-Process -Name EXCEL -ErrorAction SilentlyContinue)
if ($existingExcel.Count -gt 0) {
 foreach ($proc in $existingExcel) {
   Write-Output ('EXCEL_BUSY_DIAGNOSTIC pid='+$proc.Id+' session='+$proc.SessionId+' visibleWindow='+($proc.MainWindowHandle -ne 0))
 }
 throw 'EXCEL_ALREADY_RUNNING_RESEARCH_HOLD'
}
$excel=$null;$book=$null;$sheet=$null;$housing=$null
try {
 $excel=New-Object -ComObject Excel.Application
 $excel.Visible=$false;$excel.DisplayAlerts=$false;$excel.EnableEvents=$false;$excel.AutomationSecurity=3
 $book=$excel.Workbooks.Open($path,0,$true)
 if (-not $book.ReadOnly) {throw 'SALARY_BOOK_NOT_READONLY'}
 if ($IntegratedWorkbook) {
  if (-not $book.HasVBProject -or [string]$book.Worksheets.Item('操作画面').Range('A1').Value2 -notlike '*統合検証専用・正式配布HOLD*') {throw 'INTEGRATED_SALARY_SCOPE_HOLD'}
 } elseif ($book.Worksheets.Count -ne 2 -or $book.HasVBProject) {throw 'SALARY_SCOPE_HOLD'}
 $sheet=$book.Worksheets.Item('給与年収・研究')
 if ($sheet.Name -cne '給与年収・研究') {throw 'SALARY_SHEET_HOLD'}
 $housing=$book.Worksheets.Item('住宅併用・研究')
 if ($housing.Name -cne '住宅併用・研究' -or -not $housing.ProtectContents) {throw 'HOUSING_SHEET_HOLD'}
 $count=0
 foreach ($case in $p.cases) {
  foreach ($addr in @('B4','B5','B6','B7','B8','D4','D5','D6','D7','D8','D9','D13','D14','D15','D16','D17','D18','D19','D20','D22','D23','B51','B52','B53','B54')) {
   $value=$case.cells.PSObject.Properties[$addr].Value
   $cell=$sheet.Range($addr)
   if ($value -is [string]) {$cell.Value2=[string]$value} else {$cell.Value2=[double]$value}
  }
  $excel.CalculateFull()
  if ([string]$sheet.Range('B12').Value2 -cne '研究試算可能') {throw ('SALARY_GATE_HOLD case='+$count)}
  foreach ($addr in @('B13','B14','B15','B16','B17','B18','B19')) {
   $value=$sheet.Range($addr).Value2;$expected=$case.expected.PSObject.Properties[$addr].Value
   if ($null -eq $value -or $value -is [string] -or [math]::Abs([double]$value-[double]$expected) -gt 0.00000001) {throw ('SALARY_NUMERIC_HOLD case='+$count+' field='+$addr)}
  }
  if ([string]$sheet.Range('B20').Value2 -cne '未提供（研究専用）') {throw 'SALARY_CERTIFIED_LIMIT_LEAK'}
  $count++
 }
 # Restore a known verified enhanced general-life case before gate tests.
 $enhanced=@($p.cases | Where-Object {$_.cells.D20 -ceq '対象'})[-1]
 foreach ($addr in @('B4','B5','B6','B7','B8','D4','D5','D6','D7','D8','D9','D13','D14','D15','D16','D17','D18','D19','D20','D22','D23','B51','B52','B53','B54')) {
   $v=$enhanced.cells.PSObject.Properties[$addr].Value
   $cell=$sheet.Range($addr)
   if ($v -is [string]) {$cell.Value2=[string]$v} else {$cell.Value2=[double]$v}
 }
 $excel.CalculateFull()
 $sheet.Range('B53').Value2=[double]183457
 $excel.CalculateFull()
 if ([double]$sheet.Range('B56').Value2 -ne 83457 -or [string]$sheet.Range('B19').Value2 -ne '') {throw 'MEDICAL_RETURN_HOLD_MISMATCH'}
 $sheet.Range('B53').Value2=[double]0
 $sheet.Range('B54').Value2=[string]'確定申告'
 $excel.CalculateFull()
 if ([string]$sheet.Range('B19').Value2 -ne '') {throw 'RETURN_MODE_NOT_BLOCKED'}
 $sheet.Range('B54').Value2=[string]'ワンストップ'
 $sheet.Range('D20').Value2=[string]'未確認'
 $excel.CalculateFull()
 if ([string]$sheet.Range('B19').Value2 -ne '') {throw 'SALARY_UNKNOWN_LIFE_EXCEPTION_NOT_BLOCKED'}
 $sheet.Range('D20').Value2=[string]'対象'
 $sheet.Range('D9').Value2=[double]0
 $excel.CalculateFull()
 if ([string]$sheet.Range('B19').Value2 -ne '') {throw 'SALARY_UNDER23_CONFLICT_NOT_BLOCKED'}
 $sheet.Range('D20').Value2=[string]'対象外'
 $sheet.Range('D22').Value2=[double]750001
 $sheet.Range('D4').Value2=[string]'一般'
 $excel.CalculateFull()
 if ([string]$sheet.Range('B19').Value2 -ne '') {throw 'SALARY_SPOUSE_DOUBLE_COUNT_NOT_BLOCKED'}
 $sheet.Range('D22').Value2=[double]0
 $sheet.Range('D4').Value2=[string]'なし'
 $sheet.Range('D5').Value2=[double]31
 $excel.CalculateFull()
 foreach ($addr in @('B13','B14','B15','B16','B17','B18','B19')) {if ([string]$sheet.Range($addr).Value2 -ne '') {throw 'SALARY_STALE_OUTPUT'}}
 # Independent return trials: reset all previously modified inputs.
 foreach ($addr in @('D5','D6','D7','D8','D9','D13','D14','D15','D16','D17','D18','D19','D22','D23','B52')) {$sheet.Range($addr).Value2=[double]0}
 $sheet.Range('D4').Value2=[string]'なし'
 $sheet.Range('D20').Value2=[string]'対象外'
 $sheet.Range('B51').Value2=[string]'なし'
 $sheet.Range('B8').Value2=[string]'照合済'
 $sheet.Range('B54').Value2=[string]'確定申告'
 $sheet.Range('B5').Value2=[double]7348000
 $sheet.Range('B6').Value2=[double]862000
 $sheet.Range('B53').Value2=[double]183457
 if ($p.returnCases.Count -ne 12) {throw 'RETURN_FIXTURE_COUNT'}
 foreach ($case in $p.returnCases) {
   $sheet.Range('B4').Value2=[double]$case.year
   $sheet.Range('B7').Value2=[string]$(if ($case.municipality -ceq 'standard') {'標準市町村'} else {'標準指定都市'})
   $sheet.Range('B63').Value2=[double]$case.donation
   $excel.CalculateFull()
   if ([string]$sheet.Range('B64').Value2 -cne '研究試算可能' -or [string]$sheet.Range('B19').Value2 -ne '') {throw 'RETURN_GATE_HOLD'}
   foreach ($addr in @('B56','B65','B66','B67')) {
     $value=$sheet.Range($addr).Value2
     if ($null -eq $value -or $value -is [string] -or [double]$value -ne [double]$case.expected.PSObject.Properties[$addr].Value) {throw ('RETURN_NUMERIC_HOLD field='+$addr)}
   }
 }
 [void]$sheet.Range('B63').ClearContents()
 $excel.CalculateFull()
 foreach ($addr in @('B65','B66','B67')) {if ([string]$sheet.Range($addr).Value2 -ne '') {throw 'RETURN_STALE_OUTPUT'}}

 # Housing tests use only the exact-run synthetic manifest, no client data.
 if ($p.housingCases.Count -ne 24) {throw 'HOUSING_FIXTURE_COUNT'}
 $housingCount=0
 $housingTimes=@()
 foreach ($case in $p.housingCases) {
   foreach ($prop in $case.cells.PSObject.Properties) {
     $v=$prop.Value
     if ($v -is [string]) {$sheet.Range($prop.Name).Value2=[string]$v}
     else {$sheet.Range($prop.Name).Value2=[double]$v}
   }
   foreach ($prop in $case.housing.PSObject.Properties) {
     $v=$prop.Value
     if ($v -is [string]) {$housing.Range($prop.Name).Value2=[string]$v}
     else {$housing.Range($prop.Name).Value2=[double]$v}
   }
   $timer=[Diagnostics.Stopwatch]::StartNew()
   $excel.CalculateFull()
   $timer.Stop();$housingTimes+=$timer.Elapsed.TotalMilliseconds
   if ([string]$housing.Range('B8').Value2 -cne '研究試算可能') {throw ('HOUSING_GATE_HOLD case='+$housingCount)}
   foreach ($prop in $case.expected.PSObject.Properties) {
     $value=$housing.Range($prop.Name).Value2
     if ($null -eq $prop.Value) {if ([string]$value -ne '') {throw ('HOUSING_EXPECTED_BLANK '+$prop.Name)};continue}
     if ($null -eq $value -or $value -is [string] -or [math]::Abs([double]$value-[double]$prop.Value) -gt 0.00000001) {
       throw ('HOUSING_NUMERIC_HOLD case='+$housingCount+' field='+$prop.Name+' expected='+$prop.Value+' actual='+$value)
     }
   }
   if ([string]$housing.Range('B28').Value2 -cne '未提供（研究専用）') {throw 'HOUSING_CERTIFIED_LIMIT_LEAK'}
   $housingCount++
 }
 # Reject stale outputs after valid results, restoring each input independently.
 foreach ($gate in @('eligibility','acquisition','moveYear','credit','relative','filing','donation')) {
   switch ($gate) {
     'eligibility' {$housing.Range('B7').Value2=[string]'未確認'}
     'acquisition' {$housing.Range('B6').Value2=[string]'特定取得等'}
     'moveYear' {$housing.Range('B5').Value2=[double]2015}
     'credit' {[void]$housing.Range('B4').ClearContents()}
     'relative' {$sheet.Range('D23').Value2=[double]850000}
     'filing' {$sheet.Range('B54').Value2=[string]'ワンストップ'}
     'donation' {[void]$sheet.Range('B63').ClearContents()}
   }
   $excel.CalculateFull()
   if ([string]$housing.Range('B8').Value2 -ceq '研究試算可能') {throw ('HOUSING_INVALID_GATE '+$gate)}
   foreach ($addr in @('B14','C14','B16','C16','B19','C19','B20','C20','B23','B24','B25','B26','B27','B54','B55','B56','B57')) {
     if ([string]$housing.Range($addr).Value2 -ne '') {throw ('HOUSING_STALE_OUTPUT '+$gate+' '+$addr)}
   }
   switch ($gate) {
     'eligibility' {$housing.Range('B7').Value2=[string]$case.housing.B7}
     'acquisition' {$housing.Range('B6').Value2=[string]$case.housing.B6}
     'moveYear' {$housing.Range('B5').Value2=[double]$case.housing.B5}
     'credit' {$housing.Range('B4').Value2=[double]$case.housing.B4}
     'relative' {$sheet.Range('D23').Value2=[double]0}
     'filing' {$sheet.Range('B54').Value2=[string]'確定申告'}
     'donation' {$sheet.Range('B63').Value2=[double]$case.cells.B63}
   }
   $excel.CalculateFull()
   if ([string]$housing.Range('B8').Value2 -cne '研究試算可能') {throw ('HOUSING_RESTORE_HOLD '+$gate)}
 }
 if ($p.comparisonCases.Count -ne 48) {throw 'COMPARISON_FIXTURE_COUNT'}
 $comparisonCount=0
 foreach ($case in $p.comparisonCases) {
   foreach ($prop in $case.cells.PSObject.Properties) {
     if ($prop.Value -is [string]) {$sheet.Range($prop.Name).Value2=[string]$prop.Value}
     else {$sheet.Range($prop.Name).Value2=[double]$prop.Value}
   }
   foreach ($prop in $case.housing.PSObject.Properties) {
     if ($prop.Value -is [string]) {$housing.Range($prop.Name).Value2=[string]$prop.Value}
     else {$housing.Range($prop.Name).Value2=[double]$prop.Value}
   }
   $excel.CalculateFull()
   if ([string]$housing.Range('B8').Value2 -cne '研究試算可能') {throw 'COMPARISON_BASE_GATE'}
   if ($null -eq $case.expected) {
     if ([string]$housing.Range('B42').Value2 -ceq '比較可能') {throw 'COMPARISON_INVALID_GATE'}
     foreach ($addr in @('B43','B44','B45','B46')) {
       if ([string]$housing.Range($addr).Value2 -ne '') {throw ('COMPARISON_STALE '+$addr)}
     }
   } else {
     if ([string]$housing.Range('B42').Value2 -cne '比較可能') {throw 'COMPARISON_VALID_GATE'}
     foreach ($prop in $case.expected.PSObject.Properties) {
       $actual=$housing.Range($prop.Name).Value2
       if ($prop.Value -is [string]) {
         if ([string]$actual -cne $prop.Value) {throw ('COMPARISON_TEXT '+$prop.Name)}
       } elseif ($null -eq $actual -or $actual -is [string] -or [math]::Abs([double]$actual-[double]$prop.Value) -gt 0.00000001) {
         throw ('COMPARISON_NUMERIC case='+$comparisonCount+' field='+$prop.Name+' expected='+$prop.Value+' actual='+$actual)
       }
     }
     foreach ($addr in @('B39','B40','B41')) {
       $old=$housing.Range($addr).Value2
       $housing.Range($addr).Value2=[string]'未確認'
       $excel.CalculateFull()
       if ([string]$housing.Range('B42').Value2 -ceq '比較可能') {throw 'COMPARISON_UNCONFIRMED_GATE'}
       foreach ($out in @('B43','B44','B45','B46')) {
         if ([string]$housing.Range($out).Value2 -ne '') {throw 'COMPARISON_UNCONFIRMED_STALE'}
       }
       $housing.Range($addr).Value2=[string]$old
       $excel.CalculateFull()
     }
   }
   $comparisonCount++
 }
 Write-Output ('HOUSING_COMPARISON_PC1_PARITY_PASS cases='+$comparisonCount+' synthetic only; release HOLD')
 Write-Output ('HOUSING_GRID_RECALC_MS mean='+($housingTimes | Measure-Object -Average).Average+' max='+($housingTimes | Measure-Object -Maximum).Maximum)
 Write-Output ('HOUSING_RETURN_PC1_PARITY_PASS cases='+$housingCount+' gates=7 synthetic only; release HOLD')
 Write-Output 'SOURCE_FREE_RETURN_PC1_PARITY_PASS cases=12 synthetic only; release HOLD'
 if ($IntegratedWorkbook) {
  $operationSheet=$book.Worksheets.Item('操作画面')
  if ([string]$operationSheet.Range('B8').Value2 -ne '' -or [string]$operationSheet.Range('B12').Value2 -ne '') {throw 'SALARY_RESEARCH_LEAKED_INTO_STANDARD_INPUT_OR_LIMIT'}
  [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($operationSheet)
  Write-Output 'INTEGRATED_SALARY_REVIEW_XLSM_STANDARD_INPUT_UNCHANGED'
 }
 Write-Output ('SOURCE_FREE_SALARY_PC1_PARITY_PASS cases='+$count+' synthetic only; release HOLD')
} finally {
 if ($housing) {[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($housing)}
 if ($sheet) {[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($sheet)}
 if ($book) {$book.Close($false);[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($book)}
 if ($excel) {$excel.Quit();[void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($excel)}
 [GC]::Collect();[GC]::WaitForPendingFinalizers()
}
