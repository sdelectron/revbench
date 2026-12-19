param([string]$Folder,[int]$Count)
$ErrorActionPreference='Stop'
$d=(Get-Item $Folder).FullName
$vswhere=Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$dev=Join-Path $vs 'Common7\Tools\VsDevCmd.bat'
$env:GHIDRA_HEADLESS_MAXMEM='1G'
$gh=Join-Path $env:GHIDRA_HOME 'support/analyzeHeadless.bat'
Push-Location $d
try{
 cmd /c "call `"$dev`" -arch=x64 && cl /nologo /std:c17 /O2 /GS- /LD night.c /link /NOENTRY /NODEFAULTLIB /OUT:night.dll"
 if($LASTEXITCODE){throw 'compile'}
 & $gh $d job -import "$d/night.dll" -max-cpu 2 -scriptPath $d -postScript Recover.java $d -deleteProject *> "$d/analysis.log"
 if($LASTEXITCODE -or (Get-ChildItem "$d/f*.txt").Count -ne $Count){throw 'export'}
}finally{Pop-Location}
