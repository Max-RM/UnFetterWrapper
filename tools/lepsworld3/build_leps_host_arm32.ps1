param(
    [switch]$Diagnostics,
    [ValidateSet('LepsWorld3','GeometryDash')][string]$Game = 'LepsWorld3',
    [string]$OutputRoot,
    [string]$Clang = 'C:\llvm-mingw\bin\clang.exe',
    [string]$Linker = 'C:\llvm-mingw\bin\ld.lld.exe',
    [string]$SdkRoot = 'C:\Program Files (x86)\Windows Kits\10',
    [string]$SdkVersion = '10.0.22621.0',
    [string]$MsvcInclude = 'C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Tools\MSVC\14.39.33519\include'
)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$tag = if ($Game -eq 'GeometryDash') { 'gd' } else { 'leps' }
if (!$OutputRoot) { $OutputRoot = $repo }
if ($Diagnostics) { $tag += '-debug' }
$build = Join-Path $OutputRoot "build-$tag\obj-arm32"
$dist = Join-Path $OutputRoot "dist-$tag"
New-Item -ItemType Directory -Force -Path $build, $dist | Out-Null
$obj = Join-Path $build 'wrapper.obj'
$inc = Join-Path $SdkRoot "Include\$SdkVersion"
$um = Join-Path $SdkRoot "Lib\$SdkVersion\um\arm"
$gd = Join-Path $PSScriptRoot '..\gd'
$source = if ($Game -eq 'GeometryDash') { "$gd\gd_host.c" } else { "$PSScriptRoot\leps_host.c" }
$flags = @('--target=thumbv7-pc-windows-msvc','-march=armv7-a','-mfpu=neon','-mfloat-abi=hard','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-Wall','-Wno-microsoft-cast','-Wno-ignored-attributes','-D_WIN32_WINNT=0x0603','-DWINVER=0x0603','-isystem',$MsvcInclude,'-isystem',"$inc\um",'-isystem',"$inc\shared",'-isystem',"$inc\ucrt")
$subsystem = 'console'
if (!$Diagnostics) {
    $subsystem = 'windows'
    $flags += @('-DNDEBUG','-Wno-unused-function','-Wno-unused-variable','-Wno-unused-but-set-variable')
}
& $Clang @flags -DUNFETTER_DLL -c $source -o $obj
if ($LASTEXITCODE -ne 0) { throw 'ARM32 compilation failed' }
& $Linker -flavor link /dll /noentry /machine:arm /subsystem:windows,6.02 /nodefaultlib /brepro "/out:$dist\UnFetterWrapper.DLL" "/implib:$build\wrapper.lib" $obj "$um\kernel32.lib" "$um\user32.lib" "$um\armrt.lib"
if ($LASTEXITCODE) { throw 'Wrapper linking failed' }
& $Clang @flags -c "$gd\launcher.c" -o "$build\launcher.obj"
if ($LASTEXITCODE) { throw 'Launcher compilation failed' }
& $Linker -flavor link /machine:arm "/subsystem:$subsystem,6.02" /entry:mainCRTStartup /nodefaultlib /brepro "/out:$dist\UnFetterWrapper.$Game.exe" "$build\launcher.obj" "$build\wrapper.lib" "$um\kernel32.lib"
if ($LASTEXITCODE -ne 0) { throw 'ARM32 linking failed' }
Write-Output "Built $dist\UnFetterWrapper.$Game.exe"
$shims = @('PhoneAppModelHost')
if ($Game -eq 'GeometryDash') { $shims += 'PhoneAudioSes' }
foreach ($shim in $shims) {
    & $Clang @flags -c "$gd\$shim.c" -o "$build\$shim.obj"
    if ($LASTEXITCODE) { throw "$shim compilation failed" }
    & $Linker -flavor link /dll /machine:arm /subsystem:windows,6.02 /entry:DllMain /nodefaultlib /brepro "/def:$gd\$shim.def" "/out:$dist\$shim.dll" "/implib:$build\$shim.lib" "$build\$shim.obj" "$um\kernel32.lib" "$um\armrt.lib" "$um\ole32.lib"
    if ($LASTEXITCODE) { throw "$shim linking failed" }
    Write-Output "Built $dist\$shim.dll"
}
