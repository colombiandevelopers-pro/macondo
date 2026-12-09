# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

param(
    [Parameter(Mandatory=$true)][string]$SourceMaco,
    [Parameter(Mandatory=$true)][string]$Pcode,
    [Parameter(Mandatory=$true)][string]$Output
)
& (Join-Path $PSScriptRoot 'run_build_port.ps1') -Port genesis -SourceMaco $SourceMaco -Pcode $Pcode -Output $Output
exit $LASTEXITCODE
