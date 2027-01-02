# Resolve a preinstalled Python 3.11. No installer, registry writes, or elevation.
$ErrorActionPreference = 'Stop'
$candidates = [System.Collections.Generic.List[string]]::new()
function Add-Candidate([string]$p) {
    if ($p -and $p -notmatch '(?i)\\WindowsApps\\' -and
        (Test-Path -LiteralPath $p -PathType Leaf) -and -not $candidates.Contains($p)) {
        $candidates.Add($p)
    }
}
foreach ($cmd in @(Get-Command python.exe -CommandType Application -All -ErrorAction SilentlyContinue)) {
    Add-Candidate $cmd.Source
}
foreach ($root in @($env:LOCALAPPDATA, $env:ProgramFiles, $env:ProgramW6432)) {
    if ($root) {
        Add-Candidate (Join-Path $root 'Programs\Python\Python311\python.exe')
        Add-Candidate (Join-Path $root 'Python311\python.exe')
    }
}
Add-Candidate 'C:\Python311\python.exe'
foreach ($key in @('HKCU:\Software\Python\PythonCore\3.11\InstallPath',
                   'HKLM:\Software\Python\PythonCore\3.11\InstallPath',
                   'HKLM:\Software\WOW6432Node\Python\PythonCore\3.11\InstallPath')) {
    try {
        $item = Get-Item -LiteralPath $key -ErrorAction Stop
        Add-Candidate ([string]$item.GetValue('ExecutablePath'))
        $root = [string]$item.GetValue('')
        if ($root) { Add-Candidate (Join-Path $root 'python.exe') }
    } catch {}
}
$launcher = Get-Command py.exe -CommandType Application -ErrorAction SilentlyContinue
if ($launcher -and $launcher.Source -notmatch '(?i)\\WindowsApps\\') {
    try {
        $listed = @(& $launcher.Source -0p 2>$null)
        foreach ($line in $listed) {
            if ([string]$line -match '([A-Za-z]:\\.*\\python\.exe)\s*$') { Add-Candidate $Matches[1].Trim() }
        }
    } catch {}
}
$selected = $null
foreach ($candidate in $candidates) {
    try {
        $probe = @(& $candidate -I -c "import sys,struct,venv; print('PY311_X64_OK' if sys.version_info[:2]==(3,11) and struct.calcsize('P')==8 else 'NO')" 2>$null)
        if ($LASTEXITCODE -eq 0 -and $probe -contains 'PY311_X64_OK') { $selected = $candidate; break }
    } catch {}
}
if (-not $selected) { throw 'EXCEL_EXISTING_PYTHON_311_NOT_FOUND; install or repair user-scoped Python separately; no automatic install attempted' }
if (-not $env:RUNNER_TEMP -or -not $env:GITHUB_PATH -or $env:GITHUB_RUN_ID -notmatch '^\d+$' -or $env:GITHUB_RUN_ATTEMPT -notmatch '^\d+$') { throw 'EXCEL_JOB_SCOPE_INVALID' }
$runtime = Join-Path $env:RUNNER_TEMP ('furusato-python-' + $env:GITHUB_RUN_ID + '-' + $env:GITHUB_RUN_ATTEMPT)
if (Test-Path -LiteralPath $runtime) { throw 'EXCEL_JOB_RUNTIME_ALREADY_EXISTS' }
& $selected -I -m venv $runtime
if ($LASTEXITCODE -ne 0) { throw 'EXCEL_JOB_VENV_HOLD' }
$scripts = Join-Path $runtime 'Scripts'
$python = Join-Path $scripts 'python.exe'
& $python -I -c "import sys, pip; assert sys.version_info[:2] == (3,11); print('EXCEL_JOB_PYTHON_311_PASS')"
if ($LASTEXITCODE -ne 0) { throw 'EXCEL_JOB_PYTHON_RUNTIME_HOLD' }
Add-Content -LiteralPath $env:GITHUB_PATH -Value $scripts -Encoding UTF8
