# Save only verified synthetic worksheet evidence on PC1; no upload.
#Requires -Version 5.1
param([Parameter(Mandatory=$true)][string]$Root,[Parameter(Mandatory=$true)][string]$SourceRoot)
$ErrorActionPreference='Stop'
if($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_REPOSITORY -cne 'tanaka456jp/Furusato_nouzei' -or $env:GITHUB_REF -cne 'refs/heads/qa/excel-v41836-final-display-20261208' -or $env:RUNNER_NAME -cne 'PC1-Furusato-Excel'){throw 'PC1_SCOPE_REQUIRED'}
$head='07f22f215a4db2b2f896ab4735379b98203efaec'
$hash='8bbd4974314ffe2048d792efbae4d8faf7a9a2aeec37763dcaeeebb1d6c011f5'
$Root=[IO.Path]::GetFullPath($Root)
$base=[IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\')+'\'
$runKey='furusato-display-'+$env:GITHUB_RUN_ID+'-'+$env:GITHUB_RUN_ATTEMPT
if(-not $Root.StartsWith($base,[StringComparison]::OrdinalIgnoreCase) -or [IO.Path]::GetFileName($Root) -cne $runKey){throw 'ISOLATED_ROOT_REQUIRED'}
if(-not (Test-Path -LiteralPath (Join-Path $Root 'display_original.json') -PathType Leaf)){Write-Host 'NO_DISPLAY_TRANSACTION_NO_EVIDENCE';return}
$marker=Join-Path $Root 'display_restored.ok'
if(-not (Test-Path -LiteralPath $marker -PathType Leaf) -or (Get-Content -LiteralPath $marker -Raw).Trim() -cne 'RESTORED_VERIFIED'){throw 'RESTORE_NOT_VERIFIED_KEEP_TEMP'}
if((git -C $SourceRoot rev-parse HEAD).Trim() -cne $head){throw 'WRONG_SOURCE_HEAD'}
$verifier=Join-Path $SourceRoot 'tools\verify_release_display_matrix.py'
$local=[Environment]::GetFolderPath([Environment+SpecialFolder]::LocalApplicationData)
if(-not $local -or -not [IO.Path]::IsPathRooted($local)){throw 'LOCAL_APP_DATA_UNAVAILABLE'}
$folder=Join-Path $local 'FurusatoQAEvidence'
if(Test-Path -LiteralPath $folder){
    if((Get-Item -LiteralPath $folder -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'EVIDENCE_ROOT_REPARSE_POINT'}
}else{[void][IO.Directory]::CreateDirectory($folder)}
$dest=Join-Path $folder $runKey
if(Test-Path -LiteralPath $dest){throw 'REFUSE_EVIDENCE_OVERWRITE'}
$cases=@(@{name='display-100';mode='1920x1080@100'},@{name='display-150';mode='1366x768@150'})
$names=@('display_review.json','review_excel_window_sheet_only.png','review_excel_window_lower_section.png','review_excel_window_mortgage_and_projection.png','review_excel_window_municipality.png')
$verified=@()
foreach($case in $cases){
    $from=Join-Path $Root $case.name
    $pass=Join-Path $from 'display_acceptance.json'
    if(-not (Test-Path -LiteralPath $pass -PathType Leaf)){continue}
    $tmp=Join-Path $Root ($case.name+'-recheck.json')
    python $verifier --workbook-sha256 $hash --source-head $head --folders $from --modes $case.mode --output $tmp
    if($LASTEXITCODE -ne 0){throw 'EVIDENCE_SOURCE_RECHECK_FAILED'}
    $to=Join-Path $dest $case.name
    [void][IO.Directory]::CreateDirectory($to)
    foreach($name in $names){
        $src=Join-Path $from $name
        if((Get-Item -LiteralPath $src -Force).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'EVIDENCE_FILE_REPARSE_POINT'}
        $target=Join-Path $to $name
        Copy-Item -LiteralPath $src -Destination $target
        if((Get-FileHash -LiteralPath $src -Algorithm SHA256).Hash -cne (Get-FileHash -LiteralPath $target -Algorithm SHA256).Hash){throw 'EVIDENCE_COPY_HASH_MISMATCH'}
    }
    python $verifier --workbook-sha256 $hash --source-head $head --folders $to --modes $case.mode --output (Join-Path $to 'display_acceptance.json')
    if($LASTEXITCODE -ne 0){throw 'EVIDENCE_LOCAL_RECHECK_FAILED'}
    $verified+= $case.mode
}
if($verified.Count -eq 0){Write-Host 'NO_VERIFIED_DISPLAY_EVIDENCE';return}
$receipt=[ordered]@{schema='furusato-pc1-local-display-retention/v1';source_head=$head;workbook_sha256=$hash;verified_modes=@($verified);original_settings_restored=$true;storage='LOCALAPPDATA_ONLY';run_id=$env:GITHUB_RUN_ID;run_attempt=$env:GITHUB_RUN_ATTEMPT}
$receipt | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $dest 'retention_receipt.json') -Encoding UTF8
# Only this sanitized receipt can be uploaded; never the PNGs or local paths.
$receipt | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $Root 'retention_receipt.json') -Encoding UTF8
Write-Host ('PRIVATE_SYNTHETIC_DISPLAY_EVIDENCE_RETAINED_COUNT='+$verified.Count)
