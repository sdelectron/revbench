$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
python -B fixtures.py
if($LASTEXITCODE){throw "fresh build required"}
$d=Get-Item work/build
$vswhere=Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$dev=Join-Path $vs 'Common7\Tools\VsDevCmd.bat'
$env:GHIDRA_HEADLESS_MAXMEM="2G"
$gh=Join-Path $env:GHIDRA_HOME 'support/analyzeHeadless.bat'
Push-Location $d
try {
cmd /c "call `"$dev`" -arch=x64 && cl /nologo /std:c17 /O2 /GS- /LD night.c /link /NOENTRY /NODEFAULTLIB /OUT:night.dll"
if($LASTEXITCODE){throw "build failed"}
} finally {Pop-Location}
& $gh $d.FullName study -import "$d/night.dll" -max-cpu 2 -scriptPath "$PWD" -postScript Recover.java $d.FullName -deleteProject *> "$d/ghidra.log"
if($LASTEXITCODE -or (Get-ChildItem "$d/f??.txt").Count -ne 37){throw "export failed"}


