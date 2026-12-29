param([string]$OutputDirectory = '')
$ErrorActionPreference = 'Stop'
$workspace = (Resolve-Path (Join-Path $PSScriptRoot '../..')).Path
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $workspace 'artifacts/acceptance/d3d11-fixture-bin' }
$null = New-Item -ItemType Directory -Path $OutputDirectory -Force
$OutputDirectory = (Resolve-Path $OutputDirectory).Path
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
$installation = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $installation) { throw 'Missing MSVC BuildTools' }
$version = (Get-Content (Join-Path $installation 'VC/Auxiliary/Build/Microsoft.VCToolsVersion.default.txt')).Trim()
$vc = Join-Path $installation "VC/Tools/MSVC/$version"
$kit = Join-Path ${env:ProgramFiles(x86)} 'Windows Kits/10'
$sdk = Get-ChildItem (Join-Path $kit 'Include') -Directory | Sort-Object Name -Descending | Select-Object -First 1 -ExpandProperty Name
$compiler = Join-Path $vc 'bin/Hostx64/x64/cl.exe'
$arguments = @('/nologo', '/EHsc', '/std:c++17', '/utf-8', '/W4', '/O2', '/MT',
    "/I$vc/include", "/I$kit/Include/$sdk/ucrt", "/I$kit/Include/$sdk/um", "/I$kit/Include/$sdk/shared", "/I$kit/Include/$sdk/winrt",
    (Join-Path $PSScriptRoot 'D3D11Fixture.cpp'), "/Fo$OutputDirectory/D3D11Fixture.obj", "/Fe$OutputDirectory/D3D11Fixture.exe",
    '/link', "/LIBPATH:$vc/lib/x64", "/LIBPATH:$kit/Lib/$sdk/ucrt/x64", "/LIBPATH:$kit/Lib/$sdk/um/x64",
    'd3d11.lib', 'dxgi.lib', 'user32.lib', 'advapi32.lib')
& $compiler @arguments
if ($LASTEXITCODE -ne 0) { throw "D3D11 fixture build failed: $LASTEXITCODE" }
Write-Output (Join-Path $OutputDirectory 'D3D11Fixture.exe')
