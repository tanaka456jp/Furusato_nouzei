# Owner-authorized cleanup of idle, empty, hidden Excel COM instances.
# Never terminate a process by PID. Never open or inspect workbook contents.
# If COM ownership or competing automation cannot be verified, stop safely.
#Requires -Version 5.1
param([int]$TargetPid=0,[long]$StartTicks=0)
$ErrorActionPreference='Stop'
if($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_REPOSITORY -cne 'tanaka456jp/Furusato_nouzei' -or
   $env:GITHUB_REF -cne 'refs/heads/qa/excel-v41836-final-display-20261208' -or
   $env:RUNNER_NAME -cne 'PC1-Furusato-Excel' -or -not [Environment]::UserInteractive -or
   (Get-Process -Id $PID).SessionId -eq 0){throw 'PC1_INTERACTIVE_SCOPE_REQUIRED'}
$session=(Get-Process -Id $PID).SessionId
function Assert-NoCompetingRunner {
    # Identify our own runner worker through the current process ancestry.
    $ancestor=[int]$PID
    $ownWorker=0
    for($i=0;$i -lt 16 -and $ancestor -gt 0;$i++){
        $p=Get-Process -Id $ancestor -ErrorAction SilentlyContinue
        if(-not $p){break}
        if($p.ProcessName -eq 'Runner.Worker'){$ownWorker=$p.Id;break}
        $c=Get-CimInstance Win32_Process -Filter ('ProcessId='+$ancestor) -ErrorAction Stop
        if(-not $c -or $c.ParentProcessId -eq $ancestor){break}
        $ancestor=[int]$c.ParentProcessId
    }
    if($ownWorker -eq 0){throw 'OWN_RUNNER_WORKER_UNVERIFIED'}
    $others=@(Get-Process -Name 'Runner.Worker' -ErrorAction SilentlyContinue | Where-Object Id -ne $ownWorker)
    Write-Host ('OTHER_RUNNER_WORKER_COUNT='+$others.Count)
    if($others.Count){throw 'OTHER_SELF_HOSTED_JOB_ACTIVE_NO_CLEANUP'}
}
function Get-SessionExcel {
    @(Get-Process -Name EXCEL -ErrorAction SilentlyContinue | Where-Object SessionId -eq $session)
}
function Test-EmptyHidden($app,[int]$expectedPid) {
    [uint32]$actualPid=0
    $handle=[IntPtr]([long]$app.Hwnd)
    if($handle -eq [IntPtr]::Zero){return $false}
    [void][QaExcelWindow]::GetWindowThreadProcessId($handle,[ref]$actualPid)
    if($actualPid -ne $expectedPid){return $false}
    if([bool]$app.Visible -or -not [bool]$app.Ready -or
       [int]$app.Workbooks.Count -ne 0 -or [int]$app.ProtectedViewWindows.Count -ne 0){return $false}
    return $true
}
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class QaExcelWindow {
 [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd,out uint pid);
}
'@
Assert-NoCompetingRunner
$initial=@(Get-SessionExcel)
if($TargetPid -eq 0){
    Write-Host ('EXCEL_INITIAL_COUNT='+$initial.Count)
    if($initial.Count -gt 8){throw 'EXCEL_PROCESS_COUNT_EXCESSIVE_HOLD'}
    $probeRoot=Join-Path $env:RUNNER_TEMP ('furusato-cleanup-probe-'+[guid]::NewGuid().ToString('N'))
    [void][IO.Directory]::CreateDirectory($probeRoot)
    try{
        foreach($candidate in $initial){
            Assert-NoCompetingRunner
            $candidate.Refresh()
            if($candidate.HasExited){continue}
            $ticks=$candidate.StartTime.Ticks
            if($candidate.MainWindowHandle -ne [IntPtr]::Zero -or ([DateTime]::Now-$candidate.StartTime).TotalMinutes -lt 60){
                Write-Host ('EXCEL_SKIPPED_VISIBLE_OR_RECENT_PID='+$candidate.Id);continue
            }
            $out=Join-Path $probeRoot ($candidate.Id.ToString()+'.out')
            $err=Join-Path $probeRoot ($candidate.Id.ToString()+'.err')
            $exe=Join-Path $PSHOME 'powershell.exe'
            $args=@('-NoProfile','-File',('"{0}"' -f $PSCommandPath),'-TargetPid',$candidate.Id,'-StartTicks',$ticks)
            Write-Host ('EXCEL_BOUNDED_PROBE_START_PID='+$candidate.Id)
            $child=Start-Process -FilePath $exe -ArgumentList $args -PassThru -WindowStyle Hidden -RedirectStandardOutput $out -RedirectStandardError $err
            try{
                if(-not $child.WaitForExit(25000)){
                    # Only terminate the child probe started above, never EXCEL.EXE.
                    if(-not $child.HasExited){$child.Kill()}
                    [void]$child.WaitForExit(5000)
                    Write-Host ('EXCEL_PROBE_TIMEOUT_NO_FORCE_PID='+$candidate.Id)
                }else{Write-Host ('EXCEL_PROBE_EXIT_CODE='+$child.ExitCode)}
                if(Test-Path -LiteralPath $out){
                    Get-Content -LiteralPath $out | Where-Object {$_ -cmatch '^(EXCEL_|EMPTY_HIDDEN_EXCEL_|OTHER_RUNNER_WORKER_COUNT=)[A-Z0-9_=; -]+foreach($candidate in $initial){
    $app=$null
    try{
        $p=Get-Process -Id $candidate.Id -ErrorAction SilentlyContinue
        if(-not $p){continue}
        $p.Refresh()
        if($p.ProcessName -ne 'EXCEL' -or $p.SessionId -ne $session -or
           $p.StartTime -ne $candidate.StartTime -or $p.MainWindowHandle -ne [IntPtr]::Zero -or
           ([DateTime]::Now-$p.StartTime).TotalMinutes -lt 60){
            Write-Host 'EXCEL_SKIPPED_VISIBLE_RECENT_OR_CHANGED';continue
        }
        # GetActiveObject only attaches to an already registered instance.
        # No new Excel, no workbook paths/names, no broad taskkill.
        Write-Host 'EXCEL_COM_ATTACH_BEGIN'
        try{$app=[Runtime.InteropServices.Marshal]::GetActiveObject('Excel.Application')}
        catch{Write-Host 'EXCEL_SKIPPED_COM_INSTANCE_NOT_REGISTERED';continue}
        Write-Host 'EXCEL_COM_ATTACH_RETURNED'
        if(-not (Test-EmptyHidden $app $p.Id)){Write-Host 'EXCEL_SKIPPED_COM_NOT_MATCHED_OR_NOT_EMPTY';continue}
        Start-Sleep -Seconds 3
        Assert-NoCompetingRunner
        $fresh=Get-Process -Id $p.Id -ErrorAction SilentlyContinue
        if(-not $fresh -or $fresh.StartTime -ne $p.StartTime -or $fresh.SessionId -ne $session){continue}
        $fresh.Refresh()
        if($fresh.MainWindowHandle -ne [IntPtr]::Zero -or -not (Test-EmptyHidden $app $p.Id)){
            Write-Host 'EXCEL_SKIPPED_STATE_CHANGED';continue
        }
        # Normal COM Quit only, with normal Excel alerts left unchanged.
        Write-Host 'EXCEL_COM_QUIT_BEGIN'
        $app.Quit()
        Write-Host ('EMPTY_HIDDEN_EXCEL_GRACEFUL_QUIT_REQUESTED_PID='+$p.Id)
    }catch{
        # No exception text may contain workbook titles, file paths or user data.
        Write-Host 'EXCEL_SAFE_CLEANUP_UNVERIFIED_NO_FORCE'
    }finally{
        if($null -ne $app){try{[void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)}catch{}}
        $app=$null
    }
}
[GC]::Collect()
[GC]::WaitForPendingFinalizers()
Start-Sleep -Seconds 3
Assert-NoCompetingRunner
$remaining=@(Get-SessionExcel)
Write-Host ('EXCEL_REMAINING_COUNT='+$remaining.Count)
if($remaining.Count){throw 'EXCEL_REMAINS_UNVERIFIED_NO_DISPLAY_CHANGE'}
Write-Host 'EXCEL_IDLE_PREFLIGHT_PASS'
} | ForEach-Object {Write-Host $_}
                }
            }finally{$child.Dispose()}
        }
    }finally{Remove-Item -LiteralPath $probeRoot -Recurse -Force -ErrorAction SilentlyContinue}
    Start-Sleep -Seconds 3
    Assert-NoCompetingRunner
    $remaining=@(Get-SessionExcel)
    Write-Host ('EXCEL_REMAINING_COUNT='+$remaining.Count)
    if($remaining.Count){throw 'EXCEL_REMAINS_UNVERIFIED_NO_DISPLAY_CHANGE'}
    Write-Host 'EXCEL_IDLE_PREFLIGHT_PASS'
    return
}
$initial=@($initial | Where-Object {$_.Id -eq $TargetPid -and $_.StartTime.Ticks -eq $StartTicks})
if($initial.Count -ne 1){Write-Host 'EXCEL_SKIPPED_TARGET_CHANGED';return}
foreach($candidate in $initial){
    $app=$null
    try{
        $p=Get-Process -Id $candidate.Id -ErrorAction SilentlyContinue
        if(-not $p){continue}
        $p.Refresh()
        if($p.ProcessName -ne 'EXCEL' -or $p.SessionId -ne $session -or
           $p.StartTime -ne $candidate.StartTime -or $p.MainWindowHandle -ne [IntPtr]::Zero -or
           ([DateTime]::Now-$p.StartTime).TotalMinutes -lt 60){
            Write-Host 'EXCEL_SKIPPED_VISIBLE_RECENT_OR_CHANGED';continue
        }
        # GetActiveObject only attaches to an already registered instance.
        # No new Excel, no workbook paths/names, no broad taskkill.
        try{$app=[Runtime.InteropServices.Marshal]::GetActiveObject('Excel.Application')}
        catch{Write-Host 'EXCEL_SKIPPED_COM_INSTANCE_NOT_REGISTERED';continue}
        if(-not (Test-EmptyHidden $app $p.Id)){Write-Host 'EXCEL_SKIPPED_COM_NOT_MATCHED_OR_NOT_EMPTY';continue}
        Start-Sleep -Seconds 3
        Assert-NoCompetingRunner
        $fresh=Get-Process -Id $p.Id -ErrorAction SilentlyContinue
        if(-not $fresh -or $fresh.StartTime -ne $p.StartTime -or $fresh.SessionId -ne $session){continue}
        $fresh.Refresh()
        if($fresh.MainWindowHandle -ne [IntPtr]::Zero -or -not (Test-EmptyHidden $app $p.Id)){
            Write-Host 'EXCEL_SKIPPED_STATE_CHANGED';continue
        }
        # Normal COM Quit only, with normal Excel alerts left unchanged.
        $app.Quit()
        Write-Host ('EMPTY_HIDDEN_EXCEL_GRACEFUL_QUIT_REQUESTED_PID='+$p.Id)
    }catch{
        # No exception text may contain workbook titles, file paths or user data.
        Write-Host 'EXCEL_SAFE_CLEANUP_UNVERIFIED_NO_FORCE'
    }finally{
        if($null -ne $app){try{[void][Runtime.InteropServices.Marshal]::ReleaseComObject($app)}catch{}}
        $app=$null
    }
}
Write-Host 'EXCEL_PROBE_FINISHED'
