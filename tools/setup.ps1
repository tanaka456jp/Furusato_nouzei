#Requires -Version 5.1
# Encoding: UTF-8 BOM (PowerShell 5.1). First-run installer on Excel 365 Windows.
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$phase = '初期化'
$folder = $PSScriptRoot
$source = Join-Path $folder 'Furusato_nouzei.xlsx'
$final = Join-Path $folder 'Furusato_nouzei.xlsm'
$moduleUtf8 = Join-Path $folder 'TaxLawUpdater.bas'
$logFile = Join-Path $folder 'setup.log'
$utf8 = New-Object System.Text.UTF8Encoding($true)
$strictUtf8 = New-Object System.Text.UTF8Encoding($false, $true)
$excel = $null; $workbook = $null; $tempBook = $null; $stagingDir = $null; $stagedSource = $null
$button = $null; $sheet = $null; $anchor = $null; $component = $null
try { [System.IO.File]::WriteAllText($logFile, ('Furusato_nouzei setup v4.18.36 ' + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss') + "`r`n"), $utf8) }
catch { Write-Host ('Unable to create setup.log: ' + $_.Exception.Message); exit 10 }
function Log([string]$message) {
    $line = '[' + (Get-Date -Format 'HH:mm:ss') + '] [' + $script:phase + '] ' + $message
    [System.IO.File]::AppendAllText($script:logFile, $line + "`r`n", $script:utf8)
    Write-Host $line
}
function Assert([bool]$ok, [string]$message) {
    if (-not $ok) { throw [System.Exception]::new($message) }
}
$code = 1
try {
    Log '開始。入力ファイルは上書きしません。'
    $phase = 'ファイル存在確認'
    Assert (Test-Path -LiteralPath $source -PathType Leaf) "Furusato_nouzei.xlsx が見つかりません。"
    Assert (Test-Path -LiteralPath $moduleUtf8 -PathType Leaf) "TaxLawUpdater.bas が見つかりません。"
    Assert (-not (Test-Path -LiteralPath $final)) "同名の出力ブックが既に存在します（上書きしません）。"
    $phase = '入力ブック事前診断'
    $inputBytes = (Get-Item -LiteralPath $source).Length
    Assert ($inputBytes -gt 20000) '入力Excelファイルが小さすぎます。再ダウンロードしてください。'
    $inputHash = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
    Log ('入力Excelを検査：' + $inputBytes + ' bytes / SHA-256 ' + $inputHash)
    # Do not bypass Windows/Office internet-file security policy. A downloaded
    # file may have a Mark-of-the-Web even after ZIP extraction.
    $internetZone = @(Get-Item -LiteralPath $source -Stream Zone.Identifier -ErrorAction SilentlyContinue)
    if ($internetZone.Count -gt 0) {
        throw 'ExcelファイルがWindowsによりインターネット由来としてブロックされています。GitHub配布物を確認し、元のZIPのプロパティ→「許可する/ブロックの解除」を選択して、新しいフォルダに再展開してください。Excelの保護ビューを全体で無効にしないでください。'
    }
    $stagingDir = Join-Path ([IO.Path]::GetTempPath()) ('Furusato_Setup_' + [Guid]::NewGuid().ToString('N'))
    [IO.Directory]::CreateDirectory($stagingDir) | Out-Null
    $stagedSource = Join-Path $stagingDir 'input.xlsx'
    [IO.File]::Copy($source, $stagedSource)
    Assert ((Get-FileHash -LiteralPath $stagedSource -Algorithm SHA256).Hash -ceq $inputHash) '作業用Excelコピーのハッシュが一致しません。'
    Log '元ファイルは変更せず、一時コピーからExcelへ読込みます。'
    $phase = 'VBA Unicode読込'
    Log 'UTF-8 VBAをUnicodeのまま読み込みます。WindowsのANSIコードページには依存しません。'
    $sourceVba = [System.IO.File]::ReadAllText($moduleUtf8, $strictUtf8)
    if ($sourceVba.Length -gt 0 -and $sourceVba[0] -eq [char]0xFEFF) {
        $sourceVba = $sourceVba.Substring(1)
    }
    Assert ($sourceVba.StartsWith('Attribute VB_Name = "TaxLawUpdater"')) 'VBAソースの属性名が不正です。'
    $sourceBody = [System.Text.RegularExpressions.Regex]::Replace(
        $sourceVba, '^Attribute VB_Name = "TaxLawUpdater"\r?\n', '')
    Assert (-not $sourceBody.StartsWith('Attribute VB_Name')) 'VBA属性行の取り除きに失敗しました。'
    Assert ($sourceBody.Contains('Public Sub TaxLawUpdate()')) '税制更新の実行プロシージャがありません。'
    $phase = 'Excel起動'
    Log 'Microsoft Excel (COM) を起動します。'
    $excel = New-Object -ComObject Excel.Application
    Assert ($null -ne $excel) 'ExcelのCOM起動に失敗しました。'
    $excel.Visible = $false
    $excel.DisplayAlerts = $false
    $excel.EnableEvents = $false
    $excel.AskToUpdateLinks = $false
    $excel.AutomationSecurity = 3
    $phase = '入力ブック読込'
    Log 'Excelブックを読込中です。'
    try {
        $workbook = $excel.Workbooks.Open($stagedSource, 0, $true)
    } catch {
        $originalOpenError = $_.Exception.Message
        Log ('Excelが配布ブックを開けませんでした: ' + $originalOpenError)
        # Try Excel's documented read-only Open and Repair mode on the
        # disposable copy. Never silently use a repaired result for tax work.
        $repair = $null
        $optional = [Type]::Missing
        try {
            $repair = $excel.Workbooks.Open(
                $stagedSource, 0, $true, $optional, $optional, $optional,
                $optional, $optional, $optional, $optional, $optional,
                $optional, $optional, $optional, 1)
            if ($null -ne $repair) {
                Log ('Excelの修復モードは開くことに成功：' + $repair.Worksheets.Count + 'シート。内容が修復された可能性があるため、製品への自動採用はしません。')
            }
        } catch {
            Log ('Excelの修復モードでも開けませんでした。詳細: ' + $_.Exception.Message)
        } finally {
            if ($null -ne $repair) { try { $repair.Close($false) } catch {} }
        }
        # A workbook generated within this SAME isolated Excel process
        # discriminates damaged/blocked input from a broken Office COM setup.
        $probe = $null
        $probeFile = Join-Path $stagingDir 'excel_probe.xlsx'
        try {
            $probe = $excel.Workbooks.Add()
            $probe.SaveAs($probeFile, 51)
            $probe.Close($false)
            $probe = $null
            $probe = $excel.Workbooks.Open($probeFile, 0, $true)
            Log 'Excel自己生成ファイルの開き直し：成功。配布ファイル固有の制限または内容を確認してください。'
        } catch {
            Log ('Excel自己生成ファイルの開き直し：失敗。OfficeのCOM起動・権限・対話セッションを点検してください。詳細: ' + $_.Exception.Message)
        } finally {
            if ($null -ne $probe) { try { $probe.Close($false) } catch {} }
        }
        throw [Exception]::new('配布Excelファイルの読込に失敗しました。Furusato_nouzei.xlsxを手動でExcelから開き、保護ビュー・修復警告・ファイルブロックを確認してください。セキュリティ設定を一括で無効化しないでください。元エラー: ' + $originalOpenError)
    }
    Assert ($null -ne $workbook) 'Excelブックを開けませんでした。'
    $phase = 'VBAプロジェクト権限'
    try {
        $count = $workbook.VBProject.VBComponents.Count
        Log ('VBAプロジェクトへのアクセス: OK（コンポーネント ' + $count + '個）')
    } catch {
        throw [System.Exception]::new('VBAプロジェクトへのアクセスが拒否されました。Excel [ファイル]→[オプション]→[トラストセンター]→[トラストセンターの設定]→[マクロの設定]→[VBAプロジェクト オブジェクトモデルへのアクセスを信頼する] を確認してください。組織で禁止されている場合は管理者に相談してください。内部エラー: ' + $_.Exception.Message)
    }
    $phase = '一時xlsm保存'
    # Preserve the FINAL workbook basename already inside the isolated temp folder.
    # Excel may rewrite Forms OnAction bindings to its SaveAs name. Using an
    # anonymous filename here left stale button macro references after moving.
    $tempBook = Join-Path $stagingDir 'Furusato_nouzei.xlsm'
    $workbook.SaveAs($tempBook, 52)
    Assert (Test-Path -LiteralPath $tempBook -PathType Leaf) 'Excelの.xlsm保存に失敗しました。'
    $phase = 'VBA Unicodeモジュール登録'
    Log 'Unicode VBAを標準モジュールへ登録します。'
    $component = $workbook.VBProject.VBComponents.Add(1) # vbext_ct_StdModule
    Assert ($null -ne $component) 'VBA標準モジュールを作成できませんでした。'
    $component.Name = 'TaxLawUpdater'
    $component.CodeModule.AddFromString($sourceBody)
    Assert ($component.CodeModule.CountOfLines -gt 50) 'VBAソースを登録できませんでした。'
    Assert ([string]$component.Name -eq 'TaxLawUpdater') ('予期しないVBAモジュール名です: ' + $component.Name)
    $phase = '再計算イベント登録'
    $eventCode = @'

Private Sub Workbook_Open()
    TaxLawUpdater.MaskUnverifiedResults
    TaxLawUpdater.BindButtons
    TaxLawUpdater.ReturnHome
    Application.Calculate
    TaxLawUpdater.RevealVerifiedResults
End Sub

Private Sub Workbook_SheetChange(ByVal Sh As Object, ByVal Target As Range)
    If Sh Is Me.Worksheets("操作画面") Or _
       Sh Is Me.Worksheets("例外・分離課税") Or _
       Sh Is Me.Worksheets("特定親族明細") Then
        TaxLawUpdater.MaskUnverifiedResults
        Application.Calculate
        TaxLawUpdater.RevealVerifiedResults
    End If
End Sub

Private Sub Workbook_SheetCalculate(ByVal Sh As Object)
    TaxLawUpdater.RevealVerifiedResults
End Sub
'@
    $bookModule = $workbook.VBProject.VBComponents.Item($workbook.CodeName).CodeModule
    try { $bookModule.AddFromString($eventCode) }
    finally { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($bookModule) }
    $phase = '操作ボタン登録'
    function Add-WorkbookButton($target, [string]$address, [string]$caption, [string]$macro) {
        $area = $null; $control = $null
        try {
            $area = $target.Range($address)
            $control = $target.Buttons().Add($area.Left + 2, $area.Top + 2, $area.Width - 4, $area.Height - 4)
            # Match the stable ID that TaxLawUpdater.BindButtons expects.
            $control.Name = if ($macro -eq 'RecalculateBatchFromEditor') {
                'btnRecalculateBatchEdits'
            } else { 'btn' + $macro }
            # Qualify with the final workbook name; Workbook_Open will rebind
            # automatically if a case is later opened under a different name.
            $control.OnAction = "'" + [IO.Path]::GetFileName($final).Replace("'", "''") + "'!TaxLawUpdater." + $macro
            $control.Characters().Text = $caption
        } finally {
            foreach ($obj in @($control, $area)) {
                if ($null -ne $obj) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($obj) }
            }
        }
    }
    $sheet = $workbook.Worksheets.Item('操作画面')
    Add-WorkbookButton $sheet 'A5' '税制を更新' 'TaxLawUpdate'
    Add-WorkbookButton $sheet 'A7' '新規入力' 'NewCase'
    Add-WorkbookButton $sheet 'B7' '案件保存' 'SaveCase'
    Add-WorkbookButton $sheet 'C7' '計算根拠' 'ShowDetails'
    Add-WorkbookButton $sheet 'D7' '計算' 'RecalculateCase'
    Add-WorkbookButton $sheet 'B5' '追加・分離' 'ShowAdvanced'
    Add-WorkbookButton $sheet 'B3' '源泉票を取込' 'ImportWithholding'
    Add-WorkbookButton $sheet 'C3' '読取内容の確認' 'ReviewWithholding'
    Add-WorkbookButton $sheet 'D3' '一括結果を表示' 'ImportWithholdingBatch'
    $batch = $workbook.Worksheets.Item('一括計算一覧')
    try {
        Add-WorkbookButton $batch 'B4' '一覧消去' 'ClearBatchOverviewWithConfirm'
        Add-WorkbookButton $batch 'K4' '全員分PDF出力' 'ExportAllBatchReferencePDFs'
        Add-WorkbookButton $batch 'J4' '選択者の個別試算' 'SimulateSelectedBatchPerson'
        $editor = $workbook.Worksheets.Item('一括入力修正')
        Add-WorkbookButton $editor 'C4' '修正値で全員再計算' 'RecalculateBatchFromEditor'
        Add-WorkbookButton $editor 'H4' '選択者の個別試算' 'SimulateSelectedBatchPerson'
    } finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($batch)
    }
    $details = $workbook.Worksheets.Item('計算根拠')
    try {
        Add-WorkbookButton $details 'A4' 'メイン画面に戻る' 'ReturnHome'
        Add-WorkbookButton $details 'B4' '印刷プレビュー' 'PrintDetails'
        Add-WorkbookButton $details 'C4' 'PDF出力' 'ExportDetails'
        foreach ($buttonName in @('btnReturnHome','btnPrintDetails','btnExportDetails')) {
            $details.Buttons().Item($buttonName).PrintObject = $false
        }
    } finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($details)
    }
    $advanced = $workbook.Worksheets.Item('例外・分離課税')
    try {
        Add-WorkbookButton $advanced 'B2' 'メイン画面に戻る' 'ReturnFromAdvanced'
    } finally {
        [void][Runtime.InteropServices.Marshal]::ReleaseComObject($advanced)
    }
    $sheet.Activate()
    $excel.ActiveWindow.Zoom = 85
    $excel.CalculateFullRebuild()
    Assert ($workbook.Worksheets.Item('自動回帰テスト').Range('B49').Value2 -ceq 'PASS') 'Excelでの内蔵回帰試験が不合格です。'
    # Excel was opened with msoAutomationSecurityForceDisable (3).
    # Do not invoke newly inserted macros from the same COM session: on PC1
    # this exact Run('TaxLawUpdater.BindButtons') call blocked for 40 min.
    # After the workbook is saved, dedicated isolated verify_stale_ui.ps1,
    # verify_vbe_compile.ps1 and verify_excel.ps1 reopen the generated XLSM,
    # execute TaxLawUpdater.BindButtons / TaxLawUpdater.RecalculateCase and
    # exercise the full macro functionality with synthetic data.
    $phase = 'VBA実行は独立受入へ委譲'
    Log 'QA_SMOKE_DEFERRED: VBA登録完了。BindButtons・再計算は生成後の隔離実機受入で検査します。'
    $phase = 'ファイル確定保存'
    Log 'マクロ付きブックを保存します。'
    $workbook.Save()
    $workbook.Close($false)
    $workbook = $null
    Assert ((Test-Path -LiteralPath $tempBook -PathType Leaf)) '一時ブックがありません。'
    # Read-only, macros-disabled reopen of the SAVED bytes. The inspection
    # must pass BEFORE moving the XLSM to the final user-visible location.
    # Do not run BindButtons here; it would conceal an invalid saved action.
    $phase = '保存済みボタン参照検証'
    $workbook = $excel.Workbooks.Open($tempBook, 0, $true)
    try {
        $bindingChecks = @(
            @{S='操作画面'; M='TaxLawUpdate'},
            @{S='操作画面'; M='NewCase'},
            @{S='操作画面'; M='SaveCase'},
            @{S='操作画面'; M='ShowDetails'},
            @{S='操作画面'; M='RecalculateCase'},
            @{S='操作画面'; M='ShowAdvanced'},
            @{S='操作画面'; M='ImportWithholding'},
            @{S='操作画面'; M='ReviewWithholding'},
            @{S='操作画面'; M='ImportWithholdingBatch'},
            @{S='計算根拠'; M='ReturnHome'},
            @{S='計算根拠'; M='PrintDetails'},
            @{S='計算根拠'; M='ExportDetails'},
            @{S='例外・分離課税'; M='ReturnFromAdvanced'},
            @{S='一括計算一覧'; M='ClearBatchOverviewWithConfirm'},
            @{S='一括計算一覧'; M='ExportAllBatchReferencePDFs'},
            @{S='一括入力修正'; M='RecalculateBatchFromEditor'},
            @{S='一括計算一覧'; M='SimulateSelectedBatchPerson'},
            @{S='一括入力修正'; M='SimulateSelectedBatchPerson'}
        )
        foreach ($entry in $bindingChecks) {
            $buttonId = if ($entry.M -ceq 'RecalculateBatchFromEditor') {
                'btnRecalculateBatchEdits'
            } else { 'btn' + $entry.M }
            $buttonName = $entry.M
            $savedButton = $null
            try {
                $savedButton = $workbook.Worksheets.Item($entry.S).Buttons().Item($buttonId)
                $actualAction = [string]$savedButton.OnAction
                if ($actualAction -match "^'([^']+)'!(.+)$") {
                    $actualAction = $Matches[1] + '!' + $Matches[2]
                }
                $expectedAction = 'Furusato_nouzei.xlsm!TaxLawUpdater.' + $buttonName
                Assert ($actualAction -ceq $expectedAction) (
                    '保存済みボタンの参照が異なります: ' + $buttonName)
                if ($buttonName -ceq 'ImportWithholding') {
                    # Check saved bytes before rebinding, not the live build.
                    Assert ([string]$savedButton.Characters().Text -ceq '源泉票を取込') '源泉徴収票PDF取込ボタンの表示名が異なります。'
                    Assert ([bool]$savedButton.Visible) '源泉徴収票PDF取込ボタンが非表示です。'
                    $pdfAnchor = $null
                    try {
                        $pdfAnchor = $workbook.Worksheets.Item('操作画面').Range('B3')
                        $left = [double]$pdfAnchor.Left
                        $top = [double]$pdfAnchor.Top
                        $right = $left + [double]$pdfAnchor.Width
                        $bottom = $top + [double]$pdfAnchor.Height
                        Assert (([double]$savedButton.Width -gt 0) -and
                            ([double]$savedButton.Height -gt 0) -and
                            ([double]$savedButton.Left -ge ($left - 1)) -and
                            ([double]$savedButton.Top -ge ($top - 1)) -and
                            (([double]$savedButton.Left + [double]$savedButton.Width) -le ($right + 1)) -and
                            (([double]$savedButton.Top + [double]$savedButton.Height) -le ($bottom + 1))) '源泉徴収票PDF取込ボタンがB3の表示領域外にあります。'
                    } finally {
                        if ($null -ne $pdfAnchor) { [void][Runtime.InteropServices.Marshal]::ReleaseComObject($pdfAnchor) }
                    }
                    Log 'SAVED_PDF_IMPORT_CONTROL_VISIBLE_AND_BOUND_PASS'
                }
            } finally {
                if ($null -ne $savedButton) {
                    [void][Runtime.InteropServices.Marshal]::ReleaseComObject($savedButton)
                }
            }
        }
        Log '保存済み全18ボタンのマクロ参照: PASS'
    } finally {
        $workbook.Close($false)
        $workbook = $null
    }
    Assert ((Get-Item -LiteralPath $tempBook).Length -gt 20000) '一時ブックのサイズが不正です。'
    $phase = 'xlsm構造確認'
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [System.IO.Compression.ZipFile]::OpenRead($tempBook)
    try {
       $names = @($archive.Entries | ForEach-Object { $_.FullName })
       Assert ($names -contains 'xl/vbaProject.bin') 'xlsm内にVBAプロジェクトがありません。'
       Assert ($names -contains 'xl/workbook.xml') 'xlsm内にExcelブックがありません。'
    } finally { $archive.Dispose() }
    $phase = '完成ファイル配置'
    Assert (-not (Test-Path -LiteralPath $final)) '出力先に既存ファイルが出現しました。上書きしません。'
    [System.IO.File]::Move($tempBook, $final)
    $tempBook = $null
    Log ('成功：' + $final)
    Log '以後は生成した.xlsmを開いて操作画面の「税制を更新」を実行してください。'
    $code = 0
} catch {
    $what = $_.Exception.ToString()
    try { Log ('失敗の原因：' + $what) } catch { Write-Host $what }
    $code = 1
} finally {
    if ($null -ne $workbook) { try { $workbook.Close($false) } catch {} }
    if ($null -ne $excel) { try { $excel.Quit() } catch {} }
    foreach ($obj in @($button, $anchor, $sheet, $component, $workbook, $excel)) {
        if ($null -ne $obj) {
            try {
                if ([System.Runtime.InteropServices.Marshal]::IsComObject($obj)) {
                    [void][System.Runtime.InteropServices.Marshal]::FinalReleaseComObject($obj)
                }
            } catch {}
        }
    }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
    if ($null -ne $tempBook -and (Test-Path -LiteralPath $tempBook)) {
        try { Remove-Item -LiteralPath $tempBook -Force } catch {}
    }
    if ($null -ne $stagingDir -and (Test-Path -LiteralPath $stagingDir)) {
        try { Remove-Item -LiteralPath $stagingDir -Recurse -Force } catch {}
    }
}
exit $code
