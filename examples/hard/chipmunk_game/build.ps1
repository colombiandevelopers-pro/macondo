# Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2

param(
    [Parameter(Mandatory=$true)][string]$ChipmunkSource,
    [string]$Gcc = ''
)
$ErrorActionPreference = 'Stop'
if (!$Gcc) { $Gcc = Join-Path $PSScriptRoot '../../../.toolchain/mingw/mingw64/bin/gcc.exe' }
$src = (Resolve-Path $ChipmunkSource).Path
if (!(Test-Path (Join-Path $src 'include/chipmunk/chipmunk.h'))) { throw 'ChipmunkSource must be a Chipmunk2D source checkout.' }
# cpHastySpace requires pthreads and is not used by this single-threaded game.
$chipmunk = @(Get-ChildItem (Join-Path $src 'src/*.c') | Where-Object Name -ne 'cpHastySpace.c' | ForEach-Object FullName)
& $Gcc -std=c99 -O2 -DNDEBUG -shared "-I$src/include" (Join-Path $PSScriptRoot 'chipmunk_game.c') @chipmunk -o (Join-Path $PSScriptRoot 'chipmunk_game.dll') -lm
if ($LASTEXITCODE -ne 0) { throw 'Chipmunk DLL compilation failed.' }
& $Gcc -std=c99 -O2 -shared (Join-Path $PSScriptRoot 'menu_helpers.c') -o (Join-Path $PSScriptRoot 'menu_helpers.dll')
if ($LASTEXITCODE -ne 0) { throw 'Menu helper DLL compilation failed.' }
