# PC1-only, owner-authorized, reversible display QA. No AV, registry edits,
# driver installation, reboot, logout or product macro execution.
param([Parameter(Mandatory=$true)][ValidateSet('Capture','Restore','Watchdog')][string]$Action,
      [Parameter(Mandatory=$true)][string]$Root,
      [string]$SourceRoot,
      [int]$ParentId=0)
$ErrorActionPreference='Stop'
if ($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_REPOSITORY -cne 'tanaka456jp/Furusato_nouzei' -or
    $env:GITHUB_REF -cne 'refs/heads/qa/excel-v41836-final-display-20261208' -or
    $env:RUNNER_NAME -cne 'PC1-Furusato-Excel' -or -not [Environment]::UserInteractive -or
    (Get-Process -Id $PID).SessionId -eq 0) { throw 'PC1_INTERACTIVE_SCOPE_REQUIRED' }
$base=[IO.Path]::GetFullPath($env:RUNNER_TEMP).TrimEnd('\')+'\'
$Root=[IO.Path]::GetFullPath($Root)
if (-not $Root.StartsWith($base,[StringComparison]::OrdinalIgnoreCase) -or
    [IO.Path]::GetFileName($Root) -notmatch '^furusato-display-\d+-\d+$') { throw 'ISOLATED_ROOT_REQUIRED' }
$stateFile=Join-Path $Root 'display_original.json'
$restored=Join-Path $Root 'display_restored.ok'
if ($Action -ne 'Capture' -and -not (Test-Path -LiteralPath $stateFile)) { return }
Add-Type -AssemblyName System.Windows.Forms
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class QaDisplay {
 [StructLayout(LayoutKind.Sequential,CharSet=CharSet.Unicode)]
 public struct Mode {
  [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Device;
  public ushort Spec,Driver,Size,Extra; public uint Fields;
  public int X,Y; public uint Orientation,FixedOutput;
  public short Color,Duplex,YResolution,TTOption,Collate;
  [MarshalAs(UnmanagedType.ByValTStr,SizeConst=32)] public string Form;
  public ushort LogPixels; public uint Bits,Width,Height,Flags,Frequency,ICMMethod,ICMIntent,Media,Dither,Reserved1,Reserved2,PanningWidth,PanningHeight;
 }
 [StructLayout(LayoutKind.Sequential)] public struct Luid { public uint Low; public int High; }
 [StructLayout(LayoutKind.Explicit,Size=72)] public struct Path {
  [FieldOffset(0)] public Luid Adapter; [FieldOffset(8)] public uint Source;
 }
 [StructLayout(LayoutKind.Explicit,Size=64)] public struct ModeInfo { [FieldOffset(0)] public uint Type; }
 [StructLayout(LayoutKind.Sequential)] public struct Header { public int Type; public uint Size; public Luid Adapter; public uint Source; }
 [StructLayout(LayoutKind.Sequential)] public struct ScaleGet { public Header H; public int Min,Current,Max; }
 [StructLayout(LayoutKind.Sequential)] public struct ScaleSet { public Header H; public int Relative; }
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern bool EnumDisplaySettings(string name,int index,ref Mode mode);
 [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern int ChangeDisplaySettingsEx(string name,ref Mode mode,IntPtr hwnd,uint flags,IntPtr param);
 [DllImport("user32.dll")] static extern int GetDisplayConfigBufferSizes(uint flags,out uint paths,out uint modes);
 [DllImport("user32.dll")] static extern int QueryDisplayConfig(uint flags,ref uint paths,[Out] Path[] path,ref uint modes,[Out] ModeInfo[] mode,IntPtr topology);
 [DllImport("user32.dll",EntryPoint="DisplayConfigGetDeviceInfo")] static extern int GetScale(ref ScaleGet packet);
 [DllImport("user32.dll",EntryPoint="DisplayConfigSetDeviceInfo")] static extern int SetScale(ref ScaleSet packet);
 static readonly int[] scales={100,125,150,175,200,225,250,300,350,400,450,500};
 static void Check(int result,string tag) { if(result!=0)throw new InvalidOperationException(tag+"_"+result); }
 public static Mode Current(string name) { Mode m=new Mode(); m.Size=(ushort)Marshal.SizeOf(typeof(Mode)); if(!EnumDisplaySettings(name,-1,ref m))throw new InvalidOperationException("CURRENT_MODE_FAILED"); return m; }
 public static Path Source() {
  if(Marshal.SizeOf(typeof(Mode))!=220 || Marshal.SizeOf(typeof(Header))!=20 || Marshal.SizeOf(typeof(ScaleGet))!=32 || Marshal.SizeOf(typeof(ScaleSet))!=24)throw new InvalidOperationException("NATIVE_LAYOUT_UNEXPECTED");
  uint p,m; Check(GetDisplayConfigBufferSizes(2,out p,out m),"DISPLAY_BUFFER");
  if(p!=1 || m==0 || m>64)throw new InvalidOperationException("SINGLE_ACTIVE_DISPLAY_REQUIRED");
  Path[] pp=new Path[p]; ModeInfo[] mm=new ModeInfo[m]; Check(QueryDisplayConfig(2,ref p,pp,ref m,mm,IntPtr.Zero),"DISPLAY_QUERY");
  if(p!=1)throw new InvalidOperationException("SINGLE_ACTIVE_DISPLAY_REQUIRED"); return pp[0];
 }
 static ScaleGet Read(Path p) {
  ScaleGet q=new ScaleGet(); q.H.Type=-3;q.H.Size=32;q.H.Adapter=p.Adapter;q.H.Source=p.Source;Check(GetScale(ref q),"DPI_GET_UNSUPPORTED");
  if(q.Min>0 || q.Max<0 || q.Current<q.Min || q.Current>q.Max || (long)q.Max-q.Min>=scales.Length)throw new InvalidOperationException("DPI_RANGE_UNEXPECTED");
  return q;
 }
 public static int Scale(Path p) {ScaleGet q=Read(p);return scales[q.Current-q.Min];}
 public static void RequireScale(Path p,int percent) {ScaleGet q=Read(p);int n=Array.IndexOf(scales,percent);if(n<0 || n+q.Min>q.Max)throw new InvalidOperationException("DPI_TARGET_UNAVAILABLE");}
 public static void ApplyScale(Path p,int percent) {
  RequireScale(p,percent);ScaleGet q=Read(p);int target=Array.IndexOf(scales,percent)+q.Min;if(target==q.Current)return;
  ScaleSet s=new ScaleSet();s.H.Type=-4;s.H.Size=24;s.H.Adapter=p.Adapter;s.H.Source=p.Source;s.Relative=target;Check(SetScale(ref s),"DPI_SET_FAILED");
 }
 public static Mode Find(string name,uint w,uint h,uint bits,uint hz,uint orientation,uint flags,uint fixedOutput) {
  for(int i=0;i<4096;i++){Mode m=new Mode();m.Size=(ushort)Marshal.SizeOf(typeof(Mode));if(!EnumDisplaySettings(name,i,ref m))break;
   if(m.Width==w && m.Height==h && m.Bits==bits && m.Frequency==hz && m.Orientation==orientation && m.Flags==flags && m.FixedOutput==fixedOutput){Check(ChangeDisplaySettingsEx(name,ref m,IntPtr.Zero,2,IntPtr.Zero),"RESOLUTION_TEST_FAILED");return m;}
  }throw new InvalidOperationException("EXACT_DRIVER_MODE_UNAVAILABLE");
 }
 public static void ApplyMode(string name,Mode m){Check(ChangeDisplaySettingsEx(name,ref m,IntPtr.Zero,0,IntPtr.Zero),"RESOLUTION_CHANGE_FAILED");}
}
'@
function Assert-NoOtherWorker {
    $ancestor=[int]$PID
    $own=0
    for($i=0;$i -lt 16 -and $ancestor -gt 0;$i++){
        $p=Get-Process -Id $ancestor -ErrorAction SilentlyContinue
        if(-not $p){break}
        if($p.ProcessName -eq 'Runner.Worker'){$own=$p.Id;break}
        $proc=Get-CimInstance Win32_Process -Filter ('ProcessId='+$ancestor) -ErrorAction Stop
        if(-not $proc -or $proc.ParentProcessId -eq $ancestor){break}
        $ancestor=[int]$proc.ParentProcessId
    }
    if($own -eq 0){throw 'OWN_RUNNER_WORKER_UNVERIFIED'}
    if(@(Get-Process -Name 'Runner.Worker' -ErrorAction SilentlyContinue | Where-Object Id -ne $own).Count){throw 'OTHER_RUNNER_ACTIVE_NO_NEW_DISPLAY_CHANGE'}
}
function Read-Display {
    $screens=@([Windows.Forms.Screen]::AllScreens)
    if($screens.Count -ne 1 -or -not $screens[0].Primary){throw 'SINGLE_PRIMARY_DISPLAY_REQUIRED'}
    $name=$screens[0].DeviceName
    $p=[QaDisplay]::Source()
    $m=[QaDisplay]::Current($name)
    [pscustomobject]@{device=$name;low=$p.Adapter.Low;high=$p.Adapter.High;source=$p.Source;width=$m.Width;height=$m.Height;bits=$m.Bits;hz=$m.Frequency;orientation=$m.Orientation;flags=$m.Flags;fixedOutput=$m.FixedOutput;scale=[QaDisplay]::Scale($p)}
}
function Assert-Source($expected,$now) {
    foreach($k in @('device','low','high','source')){if($expected.$k -ne $now.$k){throw 'DISPLAY_SOURCE_CHANGED_RESTORE_REQUIRES_OPERATOR'}}
}
function Assert-Mode($expected,$now) {
    Assert-Source $expected $now
    foreach($k in @('width','height','bits','hz','orientation','flags','fixedOutput','scale')){if($expected.$k -ne $now.$k){throw ('DISPLAY_MODE_MISMATCH_'+$k)}}
}
function Set-Target($s,[int]$w,[int]$h,[int]$scale) {
    $current=Read-Display
    Assert-Source $s $current
    if($current.width -ne $w -or $current.height -ne $h -or $current.hz -ne $s.hz -or $current.bits -ne $s.bits){
        $mode=[QaDisplay]::Find($s.device,$w,$h,$s.bits,$s.hz,$s.orientation,$s.flags,$s.fixedOutput)
        [QaDisplay]::ApplyMode($s.device,$mode)
        Start-Sleep -Seconds 3
    }
    $current=Read-Display
    Assert-Source $s $current
    [QaDisplay]::ApplyScale([QaDisplay]::Source(),$scale)
    Start-Sleep -Seconds 4
    $now=Read-Display
    $expected=$s.PSObject.Copy();$expected.width=$w;$expected.height=$h;$expected.scale=$scale
    Assert-Mode $expected $now
}
function Restore-Original {
    $s=Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
    Set-Target $s $s.width $s.height $s.scale
    Assert-Mode $s (Read-Display)
    Set-Content -LiteralPath $restored -Value 'RESTORED_VERIFIED' -Encoding ASCII
    Write-Host 'ORIGINAL_DISPLAY_RESTORED_VERIFIED'
}
if($Action -eq 'Restore'){Restore-Original;return}
if($Action -eq 'Watchdog'){
    $limit=[DateTime]::UtcNow.AddSeconds(240)
    Set-Content -LiteralPath (Join-Path $Root 'watchdog.ready') -Value 'READY' -Encoding ASCII
    while([DateTime]::UtcNow -lt $limit -and (Get-Process -Id $ParentId -ErrorAction SilentlyContinue)){
        if(Test-Path -LiteralPath $restored){return};Start-Sleep -Seconds 2
    }
    if(-not (Test-Path -LiteralPath $restored)){Restore-Original};return
}
if(Test-Path -LiteralPath $stateFile){throw 'PREVIOUS_STATE_NOT_CLEAN'}
if(-not $SourceRoot){throw 'SOURCE_ROOT_REQUIRED'}
$book=Join-Path $Root 'accepted\review\Furusato_nouzei.xlsm'
$hash='8bbd4974314ffe2048d792efbae4d8faf7a9a2aeec37763dcaeeebb1d6c011f5'
$head='07f22f215a4db2b2f896ab4735379b98203efaec'
if((Get-FileHash -LiteralPath $book -Algorithm SHA256).Hash.ToLowerInvariant() -cne $hash){throw 'WRONG_ACCEPTED_WORKBOOK'}
if((git -C $SourceRoot rev-parse HEAD).Trim() -cne $head){throw 'WRONG_SOURCE_HEAD'}
if(@(Get-Process EXCEL -ErrorAction SilentlyContinue | Where-Object SessionId -eq (Get-Process -Id $PID).SessionId).Count){throw 'EXCEL_ALREADY_OPEN_NO_DISPLAY_CHANGE'}
Assert-NoOtherWorker
$s=Read-Display
if($s.width -ne 1920 -or $s.height -ne 1080 -or $s.scale -ne 125){throw 'ORIGINAL_EXPECTED_MODE_CHANGED_NO_MUTATION'}
[QaDisplay]::RequireScale([QaDisplay]::Source(),100)
[QaDisplay]::RequireScale([QaDisplay]::Source(),150)
$null=[QaDisplay]::Find($s.device,$s.width,$s.height,$s.bits,$s.hz,$s.orientation,$s.flags,$s.fixedOutput)
$can150=$true
try{$null=[QaDisplay]::Find($s.device,1366,768,$s.bits,$s.hz,$s.orientation,$s.flags,$s.fixedOutput)}catch{$can150=$false;Write-Host '1366x768_EXACT_DRIVER_MODE_UNAVAILABLE'}
$s | ConvertTo-Json | Set-Content -LiteralPath $stateFile -Encoding UTF8
$exe=Join-Path $PSHOME 'powershell.exe'
$watch=Start-Process -FilePath $exe -ArgumentList @('-NoProfile','-File',('"{0}"' -f $PSCommandPath),'-Action','Watchdog','-Root',('"{0}"' -f $Root),'-ParentId',$PID) -PassThru -WindowStyle Hidden
try{
    for($i=0;$i -lt 20 -and -not (Test-Path -LiteralPath (Join-Path $Root 'watchdog.ready'));$i++){if($watch.HasExited){throw 'RESTORE_WATCHDOG_UNAVAILABLE'};Start-Sleep -Milliseconds 500}
    if(-not (Test-Path -LiteralPath (Join-Path $Root 'watchdog.ready'))){throw 'RESTORE_WATCHDOG_UNAVAILABLE'}
    foreach($case in @(@{w=1920;h=1080;s=100},@{w=1366;h=768;s=150})){
        if($case.s -eq 150 -and -not $can150){continue}
        $mode="$($case.w)x$($case.h)@$($case.s)"
        $folder=Join-Path $Root ('display-'+$case.s)
        try{
            Assert-NoOtherWorker
            if(@(Get-Process EXCEL -ErrorAction SilentlyContinue | Where-Object SessionId -eq (Get-Process -Id $PID).SessionId).Count){throw 'EXCEL_ALREADY_OPEN_NO_NEW_DISPLAY_CHANGE'}
            Set-Target $s $case.w $case.h $case.s
            & $exe -NoProfile -File (Join-Path $SourceRoot 'tools\probe_display_layout.ps1') -Workbook $book -EvidenceDirectory $folder -SourceHead $head
            if($LASTEXITCODE -ne 0){throw 'DISPLAY_PROBE_FAILED'}
            Assert-NoOtherWorker
            python (Join-Path $SourceRoot 'tools\verify_release_display_matrix.py') --workbook-sha256 $hash --source-head $head --folders $folder --modes $mode --output (Join-Path $folder 'display_acceptance.json')
            if($LASTEXITCODE -ne 0){throw 'DISPLAY_MATRIX_HOLD'}
            Write-Host ('EXACT_DISPLAY_PASS_'+$mode)
        }finally{
            Set-Target $s $s.width $s.height $s.scale
        }
    }
}finally{
    Restore-Original
    if($watch -and -not $watch.HasExited){[void]$watch.WaitForExit(10000)}
}
if(-not $can150){throw '1366x768_MODE_NOT_SUPPORTED_HOLD'}
