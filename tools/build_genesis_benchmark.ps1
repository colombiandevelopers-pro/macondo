# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

param([string]$BuildDir = 'build/exports/benchmark-genesis')
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$build = if ([IO.Path]::IsPathRooted($BuildDir)) { $BuildDir } else { Join-Path $root $BuildDir }
& (Join-Path $PSScriptRoot 'run_build_port.ps1') -Port genesis-benchmark `
    -SourceMaco (Join-Path $root 'examples/benchmark/main.maco') `
    -Pcode (Join-Path $build 'benchmark.pcode') -Output (Join-Path $build 'benchmark.bin')
exit $LASTEXITCODE
