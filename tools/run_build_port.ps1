# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

param(
    [Parameter(Mandatory=$true)][string]$Port,
    [Parameter(Mandatory=$true)][string]$SourceMaco,
    [Parameter(Mandatory=$true)][string]$Pcode,
    [Parameter(Mandatory=$true)][string]$Output
)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$config = Join-Path $root 'maco.config'
$common = ''; $hostPython = ''; $section = ''
if (Test-Path $config) {
    foreach ($line in Get-Content $config) {
        $line = $line.Trim()
        if ($line -match '^\[([^]]+)\]$') { $section = $Matches[1] }
        elseif ($line -match '^python\s*=\s*(.*)$') {
            if ($section -eq 'common') { $common = $Matches[1].Trim() }
            if ($section -eq 'windows') { $hostPython = $Matches[1].Trim() }
        }
    }
}
$python = if ($hostPython) { $hostPython } elseif ($common) { $common } elseif ($env:MACO_PYTHON) { $env:MACO_PYTHON } else { 'python3' }
if (($python.Contains('/') -or $python.Contains('\')) -and ![IO.Path]::IsPathRooted($python)) { $python = Join-Path $root $python }
try {
    & $python (Join-Path $root 'tools/build_port.py') --config $config $Port $SourceMaco $Pcode $Output
    exit $LASTEXITCODE
} catch {
    [Console]::Error.WriteLine("Error: cannot start Python '$python'. Install Python 3.9+ or set python in $config. $_")
    exit 1
}
