# Read-only capability preflight; no display mutation, no Excel launch.
$ErrorActionPreference='Stop'
if($env:GITHUB_ACTIONS -cne 'true' -or $env:GITHUB_REPOSITORY -cne 'tanaka456jp/Furusato_nouzei' -or $env:GITHUB_REF -cne 'refs/heads/qa/excel-v41836-final-display-20261208' -or $env:RUNNER_NAME -cne 'PC1-Furusato-Excel' -or -not [Environment]::UserInteractive -or (Get-Process -Id $PID).SessionId -eq 0){throw 'PC1_INTERACTIVE_SCOPE_REQUIRED'}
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
 [DllImport("user32.dll")] static extern int GetDisplayConfigBufferSizes(uint flags,out uint paths,out uint modes);
 [DllImport("user32.dll")] static extern int QueryDisplayConfig(uint flags,ref uint paths,[Out] Path[] path,ref uint modes,[Out] ModeInfo[] mode,IntPtr topology);
 [DllImport("user32.dll",EntryPoint="DisplayConfigGetDeviceInfo")] static extern int GetScale(ref ScaleGet packet);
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
 public static Mode Find(string name,uint w,uint h,uint bits,uint hz,uint orientation,uint flags,uint fixedOutput) {
  for(int i=0;i<4096;i++){Mode m=new Mode();m.Size=(ushort)Marshal.SizeOf(typeof(Mode));if(!EnumDisplaySettings(name,i,ref m))break;
   if(m.Width==w && m.Height==h && m.Bits==bits && m.Frequency==hz && m.Orientation==orientation && m.Flags==flags && m.FixedOutput==fixedOutput){return m;}
  }throw new InvalidOperationException("EXACT_DRIVER_MODE_UNAVAILABLE");
 }
}
'@

$screens=@([Windows.Forms.Screen]::AllScreens)
Write-Host ('ACTIVE_SCREEN_COUNT='+$screens.Count)
if($screens.Count -ne 1 -or -not $screens[0].Primary){throw 'SINGLE_PRIMARY_DISPLAY_REQUIRED'}
$device=$screens[0].DeviceName
$mode=[QaDisplay]::Current($device)
Write-Host ('CURRENT_MODE_PIXELS='+$mode.Width+'x'+$mode.Height)
try{
    $p=[QaDisplay]::Source()
    Write-Host ('CURRENT_DPI_SCALE='+[QaDisplay]::Scale($p))
    foreach($scale in @(100,150)){
        try{[QaDisplay]::RequireScale($p,$scale);Write-Host ('DPI_RANGE_INCLUDES_'+$scale+'=TRUE')}
        catch{Write-Host ('DPI_RANGE_INCLUDES_'+$scale+'=FALSE_OR_UNSUPPORTED')}
    }
}catch{Write-Host 'DPI_QUERY_UNSUPPORTED_OR_UNVERIFIED'}
foreach($size in @(@{w=1920;h=1080},@{w=1366;h=768})){
    try{
        $null=[QaDisplay]::Find($device,$size.w,$size.h,$mode.Bits,$mode.Frequency,$mode.Orientation,$mode.Flags,$mode.FixedOutput)
        Write-Host ('EXACT_ENUMERATED_DRIVER_MODE_'+$size.w+'x'+$size.h+'=TRUE')
    }catch{Write-Host ('EXACT_ENUMERATED_DRIVER_MODE_'+$size.w+'x'+$size.h+'=FALSE_OR_UNVERIFIED')}
}
Write-Host 'READ_ONLY_CAPABILITIES_NOT_DISPLAY_ACCEPTANCE'
