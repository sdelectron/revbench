$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$dir=New-Item -ItemType Directory -Force work/lua
$hashes=@{'lua.tar.gz'='4F18DDAE154E793E46EEAB727C59EF1C0C0C2B744E7B94219710D76F530629AE';'tests.tar.gz'='9581D5A7C39FFBF29B8CCDE2709083C380F7BBDDBD968DCB15712D2F2E33F4E5'}
$urls=@{'lua.tar.gz'='https://www.lua.org/ftp/lua-5.4.8.tar.gz';'tests.tar.gz'='https://www.lua.org/tests/lua-5.4.8-tests.tar.gz'}
foreach($file in $hashes.Keys){
  if(!(Test-Path "$dir/$file")){Invoke-WebRequest $urls[$file] -OutFile "$dir/$file"}
  if((Get-FileHash "$dir/$file").Hash -ne $hashes[$file]){throw 'archive mismatch'}
  tar -xf "$dir/$file" -C $dir
  if($LASTEXITCODE){throw 'extract'}
}
$vswhere=Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs=& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
$dev=Join-Path $vs 'Common7\Tools\VsDevCmd.bat'
rustc --edition=2021 --crate-type lib --emit=obj -C panic=abort -O zio.rs -o "$dir/rustzio.obj"
if($LASTEXITCODE){throw 'Rust'}
Copy-Item differential.c $dir
Push-Location $dir
try {
$src='lua-5.4.8\src'
$files=(Get-ChildItem "$src/*.c" | Where-Object BaseName -NotIn 'luac','lzio' | ForEach-Object {"$src\$($_.Name)"}) -join ' '
$objs=(Get-ChildItem "$src/*.c" | Where-Object BaseName -NotIn 'luac','lzio' | ForEach-Object {"$($_.BaseName).obj"}) -join ' '
@"
@echo off
call "$dev" -arch=x64 || exit /b 1
cl /nologo /O2 /c $files $src\lzio.c || exit /b 2
link /nologo /out:stock.exe $objs lzio.obj || exit /b 3
link /nologo /out:port.exe $objs rustzio.obj || exit /b 4
cl /nologo /O2 /I$src /DluaZ_fill=orig_fill /DluaZ_read=orig_read /DluaZ_init=orig_init /c $src\lzio.c /Fo:orig.obj || exit /b 5
cl /nologo /O2 /I$src differential.c orig.obj rustzio.obj /Fe:compare.exe || exit /b 6
"@ | Set-Content compile.cmd -Encoding ascii
cmd /c compile.cmd > compile.log
if($LASTEXITCODE){Get-Content compile.log -Tail 8;throw 'link'}
./compare.exe
if($LASTEXITCODE){throw 'state divergence'}
Set-Location lua-5.4.8-tests
foreach($exe in 'stock','port'){
  & "../$exe.exe" -e '_U=true' all.lua *> "../$exe.log"
  Get-Content "../$exe.log" -Tail 6
  if($LASTEXITCODE -or !(Select-String -Path "../$exe.log" -SimpleMatch 'final OK !!!')){throw $exe}
}
}finally{Pop-Location}
