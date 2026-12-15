function Test-SeparateTaxCases {
    param($Excel, $Book, [string]$FixturePath, [string]$PdfPath)
    $screen = $Book.Worksheets.Item('操作画面')
    $model = $Book.Worksheets.Item('分離課税詳細計算')
    $fixtures = Get-Content -LiteralPath $FixturePath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($fixtures.Count -ne 42) { throw 'Expected 42 independent split fixtures' }
    $exactPath = Join-Path (Split-Path $FixturePath) 'separate-tax-exact-v1.json'
    $edges = Get-Content -LiteralPath $exactPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($edges.Count -ne $fixtures.Count) { throw 'Expected an exact limit fixture per split case' }
    $localPath = Join-Path (Split-Path $FixturePath) 'separate-tax-local-v1.json'
    $localFixtures = Get-Content -LiteralPath $localPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($localFixtures.Count -ne 7) { throw 'Expected seven new municipality and rounding fixtures' }
    $creditPath = Join-Path (Split-Path $FixturePath) 'separate-tax-credits-v1.json'
    $creditFixtures = Get-Content -LiteralPath $creditPath -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($creditFixtures.Count -ne 21) { throw 'Expected 21 independently verified tax credit fixtures' }
    $results = [System.Collections.Generic.List[object]]::new()
    try {
        $screen.Range('B44').Value2 = '申告分離'
        $screen.Range('D44').Value2 = '確定申告'
        $screen.Range('D49').Value2 = '照合済'
        foreach ($fixture in ($fixtures + $localFixtures + $creditFixtures)) {
            $inputCase = $fixture.input
            $screen.Range('D51').Value2 = [string]$(if ($inputCase.municipality -eq 'designated') { '標準指定都市' } else { '標準市町村' })
            $row = 45
            foreach ($kind in @('ordinary','shortLand','longLand','listedDividend','generalStock','listedStock','futures')) {
                $screen.Range("B$row").Value2 = [double]$inputCase.$kind
                $row++
            }
            $creditRow = 72
            foreach ($credit in @('housingYear','housingBalance','housingPossible','domesticDividend','foreignTax','foreignIncome')) {
                $screen.Range("D$creditRow").Value2 = [double]$inputCase.PSObject.Properties[$credit].Value
                $creditRow++
            }
            $screen.Range('D45').Value2 = [double]$inputCase.nationalDeductions
            $screen.Range('D46').Value2 = [double]$inputCase.residentDeductions
            $screen.Range('D47').Value2 = [double]$inputCase.personalDifference
            $screen.Range('D48').Value2 = [double]$inputCase.donation
            $screen.Range('D50').Value2 = [double]$inputCase.year
            $Excel.Calculate()
            if ($Excel.CalculationState -ne 0) { throw "Split case not xlDone: $($fixture.id)" }
            if ([string]$model.Range('B2').Value2 -ne '計算可能') {
                throw "Split case blocked: $($fixture.id) $($model.Range('B2').Value2)"
            }
            $actual = [ordered]@{
                nationalApplied = @(16..22 | ForEach-Object { $model.Range("C$_").Value2 })
                residentApplied = @(16..22 | ForEach-Object { $model.Range("D$_").Value2 })
                nationalTaxable = @(16..22 | ForEach-Object { $model.Range("E$_").Value2 })
                residentTaxable = @(16..22 | ForEach-Object { $model.Range("G$_").Value2 })
                nationalUnused = $model.Range('B13').Value2
                residentUnused = $model.Range('B14').Value2
                nationalBefore = $model.Range('B7').Value2
                residentBefore = $model.Range('B10').Value2
                ratio = $model.Range('B6').Value2
                nationalAfter = $model.Range('K27').Value2
                residentAfter = $model.Range('O27').Value2 + $model.Range('P27').Value2
                netCost = $model.Range('S27').Value2
                limit = $screen.Range('B56').Value2
            }
            if ($fixture.exact) {
                $actual.residentBeforeParts = @('E10','E11' | ForEach-Object { $model.Range($_).Value2 })
                $actual.residentAfterParts = @('O27','P27' | ForEach-Object { $model.Range($_).Value2 })
            }
            if ($fixture.expected.creditBefore) {
                foreach ($pair in @(@('creditBefore','E'),@('creditAfter','F'))) {
                    $actual[$pair[0]] = @(9,6,4,5,8,2,3 | ForEach-Object { $model.Range(($pair[1] + $_)).Value2 })
                }
            }
            foreach ($key in $actual.Keys) {
                $got = ConvertTo-Json -Compress -InputObject $actual[$key]
                $expected = ConvertTo-Json -Compress -InputObject $fixture.expected.$key
                # Excel COM returns numbers as doubles. Compare numeric values
                # and array shape independently of JSON serializer formatting.
                $gotValues = @($actual[$key])
                $expectedValues = @($fixture.expected.$key)
                if ($gotValues.Count -ne $expectedValues.Count) { throw "Wrong shape: $($fixture.id) $key" }
                for ($i=0; $i -lt $gotValues.Count; $i++) {
                    if ($null -eq $gotValues[$i] -or [double]$gotValues[$i] -ne [double]$expectedValues[$i]) {
                        throw "Split mismatch $($fixture.id) $key observed=$got expected=$expected"
                    }
                }
            }
            if ([string]$screen.Range('B8').Value2 -ne '') { throw 'Normal amount visible in split mode' }
            $edge = if ($fixture.exact) { $fixture.exact } else { $edges | Where-Object id -eq $fixture.id }
            $exact = [ordered]@{
                maximum = $screen.Range('B69').Value2
                rounded = $screen.Range('D69').Value2
                costAtMaximum = $model.Range('S23').Value2
                costNext = $model.Range('S24').Value2
            }
            foreach ($key in $exact.Keys) {
                if ($null -eq $exact[$key] -or [double]$exact[$key] -ne [double]$edge.$key) {
                    throw "Exact split mismatch $($fixture.id) $key observed=$($exact[$key]) expected=$($edge.$key)"
                }
            }
            $results.Add([ordered]@{id=$fixture.id; input=$inputCase; expected=$fixture.expected; observed=$actual; exact_expected=$edge; exact_observed=$exact; differences=0; verdict='PASS'; calculationState=0})
        }
        if ($results.Count -ne 70) { throw 'Expected 70 complete split fixture comparisons' }
        Write-Output "EXCEL_STATUTORY_SPLIT_70_CASES_PASS" | Out-Host
        foreach ($case in @(@('D44','ワンストップ','SAFE-TAX-012'),@('D49','特例あり','SAFE-TAX-013'),@('D45',0,'SAFE-TAX-015'),@('D51','条例差・不明','SAFE-TAX-019'),@('D72',2027,'SAFE-TAX-020'),@('D75',10000000,'SAFE-TAX-023'),@('D77',100000,'SAFE-TAX-023'))) {
            $cell = $screen.Range($case[0])
            $previous = $cell.Value2
            if ($case[1] -is [int]) {
                $cell.Value2 = [double]$case[1]
            } else {
                $cell.Value2 = [string]$case[1]
            }
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -notlike ($case[2]+'*') -or [string]$screen.Range('B56').Value2 -ne '' -or [string]$screen.Range('B69').Value2 -ne '') {
                throw "Safety stop failed: $($case[2])"
            }
            if ($previous -is [double]) {
                $cell.Value2 = [double]$previous
            } else {
                $cell.Value2 = [string]$previous
            }
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -ne '計算可能' -or $null -eq $screen.Range('B56').Value2) {
                throw "Recovery failed: $($case[2])"
            }
        }
        # Preserve the fixture while exercising optional blanks and legacy conflict.
        $legacy = $Book.Worksheets.Item('例外・分離課税')
        $saved = @{}
        foreach ($addr in @('B45','B46','B47','B48','B49','B50','B51','D45','D48')) {
            $saved[$addr] = $screen.Range($addr).Value2
        }
        $old24 = $legacy.Range('B24').Value2
        try {
            $priorLimit = [double]$screen.Range('B56').Value2
            foreach ($addr in @('B45','B46','B47','B48','B49','B50','B51')) {
                if ([double]$saved[$addr] -eq 0) { [void]$screen.Range($addr).ClearContents() }
            }
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -ne '計算可能' -or [double]$screen.Range('B56').Value2 -ne $priorLimit) { throw 'Optional blank income differs from zero' }
            [void]$screen.Range('D48').ClearContents()
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -ne '計算可能' -or [string]$screen.Range('D56').Value2 -ne '') { throw 'Optional donation blank failed' }
            $legacy.Range('B24').Value2 = [double]1000000
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -notlike 'SAFE-TAX-016*' -or [string]$screen.Range('B56').Value2 -ne '') { throw 'Legacy conflict did not HOLD' }
            if ([double]$legacy.Range('B24').Value2 -ne 1000000) { throw 'Legacy value was changed' }
            if ($null -eq $old24) { [void]$legacy.Range('B24').ClearContents() } elseif ($old24 -is [string]) { $legacy.Range('B24').Value2 = [string]$old24 } else { $legacy.Range('B24').Value2 = [double]$old24 }
            [void]$screen.Range('D45').ClearContents()
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -notlike 'SAFE-TAX-011*' -or [string]$screen.Range('B56').Value2 -ne '') { throw 'Required deductions missing did not HOLD' }
            $screen.Range('D45').Value2 = [double]$saved['D45']
            $screen.Range('B47').Value2 = [double]30000000
            $Excel.Calculate()
            if ([string]$screen.Range('B55').Value2 -notlike 'SAFE-TAX-014*' -or [string]$screen.Range('B56').Value2 -ne '') { throw 'High income boundary did not HOLD' }
            Write-Output "EXCEL_SIMULATION_INPUT_BLANK_AND_LEGACY_HOLD_PASS" | Out-Host
        } finally {
            foreach ($addr in $saved.Keys) {
                $restoreCell = $screen.Range([string]$addr)
                if ($null -eq $saved[$addr]) { [void]$restoreCell.ClearContents() }
                else { $restoreCell.Value2 = [double]$saved[$addr] }
            }
            $restoreLegacy = $legacy.Range('B24')
            if ($null -eq $old24) { [void]$restoreLegacy.ClearContents() }
            elseif ($old24 -is [string]) { $restoreLegacy.Value2 = [string]$old24 }
            else { $restoreLegacy.Value2 = [double]$old24 }
            $Excel.Calculate()
            foreach ($addr in $saved.Keys) {
                $restored = $screen.Range([string]$addr).Value2
                if ($null -eq $saved[$addr]) {
                    if ($null -ne $restored) { throw 'Blank test input restoration failed' }
                } elseif ($null -eq $restored -or [double]$restored -ne [double]$saved[$addr]) {
                    throw 'Numeric test input restoration failed'
                }
            }
            if ([string]$screen.Range('B55').Value2 -ne '計算可能' -or [double]$screen.Range('B56').Value2 -ne $priorLimit) {
                throw 'Original fixture result not restored'
            }
            Write-Output "EXCEL_SIMULATION_INPUT_RESTORE_PASS" | Out-Host
        }
        # Second print page starts at row 80. Verify its computed revision
        # and tax year in actual Excel before exporting the synthetic PDF.
        $pageTwo = [string]$screen.Range('A80').Value2
        $selectedYear = [string][int]([double]$screen.Range('D50').Value2)
        # Compare the page-2 revision to the version actually displayed by
        # this SAME built workbook; never pin a superseded development version.
        $banner = [string]$screen.Range('A1').Value2
        $reviewVersion = [regex]::Match($banner, 'v\d+\.\d+\.\d+').Value
        if (-not $reviewVersion) { throw 'Version not found in review workbook banner' }
        if ($pageTwo -notlike '*所得年*' -or
            $pageTwo -notlike ('*' + $selectedYear + '*') -or
            $pageTwo -notlike ('*' + $reviewVersion + '*') -or
            $pageTwo -notlike '*税制版*') {
            throw ('Second-page year/version header not calculated: ' + $pageTwo)
        }
        # Check the print-only audit evidence against the real input cells
        # while the synthetic case is still valid. These must be copies, not
        # a second, independently editable set of tax assumptions.
        if ([string]$screen.Range('B55').Value2 -ne '計算可能') {
            throw 'Split source-to-print audit was not in a calculable state'
        }
        foreach ($copyPair in @(
            @('B89','D72'), @('D89','D73'),
            @('B90','D74'), @('D90','D75'),
            @('B91','D76'), @('D91','D77'),
            @('B92','D49'), @('D92','D51')
        )) {
            $printed = [string]$screen.Range($copyPair[0]).Value2
            $origin = [string]$screen.Range($copyPair[1]).Value2
            if ($printed -cne $origin) {
                throw ('Split print source mismatch: ' + $copyPair[0] + ' / ' + $copyPair[1])
            }
        }
        $area = [string]$screen.PageSetup.PrintArea
        $currentBeforeExport = [bool]$Excel.Run('TaxLawUpdater.ResultsAreCurrent')
        Write-Output ("EXCEL_SPLIT_PDF_BEFORE current=" + $currentBeforeExport + " calcState=" + [int]$Excel.CalculationState + " calcMode=" + [int]$Excel.Calculation) | Out-Host
        $diagnostic = [string]$Excel.Run('TaxLawUpdater.ExportDetailsDiagnosticForTest', $PdfPath)
        if ($diagnostic -notmatch '^(PASS|HOLD)\|\d+\|-?\d+
        $pdf = [System.IO.File]::ReadAllBytes($PdfPath)
        if ($pdf.Length -lt 500 -or [Text.Encoding]::ASCII.GetString($pdf, 0, 5) -ne '%PDF-') { throw 'Split PDF is invalid' }
        if ([string]$screen.PageSetup.PrintArea -ne $area) { throw 'Split PDF changed original print area' }
        # Bind the eight print-only copy cells to this exact generated PDF.
        # All fields are synthetic numbers/statuses; never log or store names.
        $proofPath = Join-Path (Split-Path -Parent $PdfPath) 'split-result.print-inputs.json'
        if (Test-Path -LiteralPath $proofPath) { throw 'Split print proof already exists' }
        $proof = [ordered]@{
            schema = 'furusato-split-pdf-printed-inputs/v1'
            pdf_sha256 = (Get-FileHash -LiteralPath $PdfPath -Algorithm SHA256).Hash.ToLowerInvariant()
            reviewVersion = $reviewVersion
            taxYear = [int]$selectedYear
            fields = [ordered]@{
                '住宅の居住開始年' = [int]$screen.Range('B89').Value2
                '適用上限反映済残高' = [int]$screen.Range('D89').Value2
                '住宅控除可能額' = [int]$screen.Range('B90').Value2
                '普通配当対象額' = [int]$screen.Range('D90').Value2
                '適格外国所得税額' = [int]$screen.Range('B91').Value2
                '調整国外所得金額' = [int]$screen.Range('D91').Value2
                '適用条件の確認状態' = [string]$screen.Range('B92').Value2
                '住民税の課税自治体' = [string]$screen.Range('D92').Value2
            }
        }
        $proof | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $proofPath -Encoding UTF8
        if (-not (Test-Path -LiteralPath $proofPath -PathType Leaf)) {
            throw 'Split print source proof was not created'
        }
        $screen.Range('D49').Value2 = '特例あり'
        $Excel.Calculate()
        foreach ($addr in @('B89','D89','B90','D90','B91','D91','B92','D92')) {
            if ([string]$screen.Range($addr).Value2 -ne '') {
                throw ('Split print audit value remained visible under HOLD: ' + $addr)
            }
        }
        if ($Excel.Run('TaxLawUpdater.TryExportDetailsToFileForTest', (Join-Path (Split-Path $PdfPath) 'unsafe-split.pdf'))) { throw 'HOLD permitted a split PDF' }
        return $results.ToArray()
    }
    finally {
        $screen.Range('B44').Value2 = '給与・通常'
        $screen.Range('D44').Value2 = '確定申告'
        $screen.Range('D49').Value2 = '未確認'
        $screen.Range('D50').Value2 = 2026.0
        $screen.Range('D51').Value2 = '標準市町村'
        [void]$screen.Range('B45:B51,D45:D48').ClearContents()
        $screen.Range('D72:D77').Value2 = 0.0
        $Excel.Calculate()
    }
}
) { throw 'Invalid split PDF diagnostic' }
        Write-Output ("EXCEL_SPLIT_PDF_DIAGNOSTIC " + $diagnostic) | Out-Host
        if ($diagnostic -cne 'PASS|100|0') { throw ('Split PDF export failed: ' + $diagnostic) }
        $pdf = [System.IO.File]::ReadAllBytes($PdfPath)
        if ($pdf.Length -lt 500 -or [Text.Encoding]::ASCII.GetString($pdf, 0, 5) -ne '%PDF-') { throw 'Split PDF is invalid' }
        if ([string]$screen.PageSetup.PrintArea -ne $area) { throw 'Split PDF changed original print area' }
        # Bind the eight print-only copy cells to this exact generated PDF.
        # All fields are synthetic numbers/statuses; never log or store names.
        $proofPath = Join-Path (Split-Path -Parent $PdfPath) 'split-result.print-inputs.json'
        if (Test-Path -LiteralPath $proofPath) { throw 'Split print proof already exists' }
        $proof = [ordered]@{
            schema = 'furusato-split-pdf-printed-inputs/v1'
            pdf_sha256 = (Get-FileHash -LiteralPath $PdfPath -Algorithm SHA256).Hash.ToLowerInvariant()
            reviewVersion = $reviewVersion
            taxYear = [int]$selectedYear
            fields = [ordered]@{
                '住宅の居住開始年' = [int]$screen.Range('B89').Value2
                '適用上限反映済残高' = [int]$screen.Range('D89').Value2
                '住宅控除可能額' = [int]$screen.Range('B90').Value2
                '普通配当対象額' = [int]$screen.Range('D90').Value2
                '適格外国所得税額' = [int]$screen.Range('B91').Value2
                '調整国外所得金額' = [int]$screen.Range('D91').Value2
                '適用条件の確認状態' = [string]$screen.Range('B92').Value2
                '住民税の課税自治体' = [string]$screen.Range('D92').Value2
            }
        }
        $proof | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $proofPath -Encoding UTF8
        if (-not (Test-Path -LiteralPath $proofPath -PathType Leaf)) {
            throw 'Split print source proof was not created'
        }
        $screen.Range('D49').Value2 = '特例あり'
        $Excel.Calculate()
        foreach ($addr in @('B89','D89','B90','D90','B91','D91','B92','D92')) {
            if ([string]$screen.Range($addr).Value2 -ne '') {
                throw ('Split print audit value remained visible under HOLD: ' + $addr)
            }
        }
        if ($Excel.Run('TaxLawUpdater.TryExportDetailsToFileForTest', (Join-Path (Split-Path $PdfPath) 'unsafe-split.pdf'))) { throw 'HOLD permitted a split PDF' }
        return $results.ToArray()
    }
    finally {
        $screen.Range('B44').Value2 = '給与・通常'
        $screen.Range('D44').Value2 = '確定申告'
        $screen.Range('D49').Value2 = '未確認'
        $screen.Range('D50').Value2 = 2026.0
        $screen.Range('D51').Value2 = '標準市町村'
        [void]$screen.Range('B45:B51,D45:D48').ClearContents()
        $screen.Range('D72:D77').Value2 = 0.0
        $Excel.Calculate()
    }
}
